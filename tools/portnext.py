#!/usr/bin/env python3
"""mcport next — automated Fabric mod porting pipeline (1.21.x Yarn -> Minecraft 26.3).

Usage:
  python3 tools/portnext.py port --name <mod> --source <git-url|dir> [--force]
  python3 tools/portnext.py batch --list mods.txt [--force]

Stages:
  1. fetch      clean checkout of upstream into ports/<name>
  2. build      patch Gradle build files (Loom 1.20.2, MC 26.3, Java 25)
  3. remap      Yarn 1.21.5 -> 26.3 class + member remapping (index-validated)
  4. wideners   convert access wideners to v2 official
  5. repair     compile + mapping-driven safe repairs (iterative)
  6. mixins     static mixin verification against the 26.3 jar
  7. build jar  Gradle build (only if compile succeeds)
  8. report     reports/<name>/port_summary.{json,md} incl. clustered worklist

Exit codes: 0 = built + mixin-verified, 2 = compiled (mixin issues), 3 = needs work.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / 'tools'
sys.path.insert(0, str(TOOLS))
from mcrepair import parse_errors, summarize_errors  # noqa: E402

ENV_SH = ROOT / 'env.sh'


def sh(cmd, cwd=None, timeout=900, log=None):
    """Run a shell command, return (rc, output)."""
    full = f'source "{ENV_SH}" && {cmd}'
    t0 = time.time()
    try:
        cp = subprocess.run(['bash', '-c', full], cwd=cwd, capture_output=True, text=True, timeout=timeout)
        out = cp.stdout + cp.stderr
        rc = cp.returncode
    except subprocess.TimeoutExpired as e:
        out = (e.stdout or '') + (e.stderr or '') + '\nTIMEOUT'
        rc = 124
    if log:
        Path(log).parent.mkdir(parents=True, exist_ok=True)
        Path(log).write_text(out)
    return rc, out, round(time.time() - t0, 1)


def py(args, timeout=600):
    t0 = time.time()
    cp = subprocess.run([sys.executable] + args, capture_output=True, text=True, timeout=timeout)
    return cp.returncode, cp.stdout + cp.stderr, round(time.time() - t0, 1)


# ---------------------------------------------------------------------------
# Worklist clustering
# ---------------------------------------------------------------------------

CLUSTERS = [
    ('render / GUI extraction', ['GuiGraphics', 'GuiGraphicsExtractor', 'RenderType', 'RenderPipelines', 'blit', 'drawString',
                                 'drawTexture', 'submit', 'SubmitNodeCollector', 'FeatureRenderer', 'RenderLayer',
                                 'extractRenderState', 'MultiBufferSource', 'VertexConsumer', 'VertexConsumerProvider']),
    ('matrix / pose stack', ['PoseStack', 'mulPose', 'MatrixStack', 'Matrix3x2f', 'Matrix3x2fStack', 'pushMatrix', 'popMatrix',
                             'translate', 'pose()', 'Quaternionf']),
    ('NBT / CompoundTag / codecs', ['CompoundTag', 'ListTag', 'StringTag', 'Tag', 'store(', 'getString', 'getInt', 'getList',
                                    'getCompound', 'getBoolean', 'Codec', 'StreamCodec', 'PacketCodec']),
    ('network payloads', ['CustomPacketPayload', 'PayloadTypeRegistry', 'playS2C', 'playC2S', 'StreamCodec', 'payload',
                          'playToClient', 'playToServer', 'ServerPlayNetworking', 'ClientPlayNetworking']),
    ('enchantments', ['Enchantment', 'EnchantmentHelper', 'EnchantmentDefinition', 'EnchantmentInSlotVisitor',
                      'runIterationOnEquipment', 'runIterationOnItem']),
    ('identifiers / registries', ['Identifier', 'ResourceLocation', 'Registry', 'BuiltInRegistries', 'TagKey', 'fromNamespaceAndPath']),
    ('containers / screens / slots', ['AbstractContainerScreen', 'AbstractContainerMenu', 'Slot', 'hoveredSlot', 'leftPos', 'topPos',
                                      'quickMoveStack', 'InventoryMenu', 'CreativeModeInventoryScreen', 'Screen']),
    ('item stack / components', ['ItemStack', 'DataComponent', 'copyFrom', 'ItemInput', 'ItemArgument', 'ItemStackMixin']),
    ('entity / world', ['LivingEntity', 'Entity', 'Level', 'isClientSide', 'dropItem', 'drop(', 'GameRules', 'ServerPlayer']),
    ('datafixer / schema', ['DataFixer', 'Schema', 'V1460', 'DSL', 'TypeTemplate']),
    ('events / callbacks / misc', []),
]


def cluster_errors(errors):
    clusters = defaultdict(list)
    for e in errors:
        blob = f"{e.get('msg', '')} {e.get('symbol', '') or ''} {e.get('location', '') or ''} {e.get('source', '') or ''} {Path(e.get('file', '')).name}"
        for name, kws in CLUSTERS:
            if any(k in blob for k in kws):
                clusters[name].append(e)
                break
        else:
            clusters['events / callbacks / misc'].append(e)
    return clusters


def write_worklist_md(path, errors, max_examples=8):
    clusters = cluster_errors(errors)
    lines = ['# Residual compile worklist (grouped by API family)', '']
    lines.append(f'Total residual javac errors: **{len(errors)}**')
    lines.append('')
    for name, _kws in CLUSTERS:
        items = clusters.get(name, [])
        if not items:
            continue
        lines.append(f'## {name} ({len(items)})')
        lines.append('')
        seen = Counter()
        for e in items:
            sig = e.get('msg', '')
            if e.get('symkind'):
                sig = f"{sig}: {e['symkind']} {e.get('symbol')}"
            if e.get('location'):
                sig += f" @ {e['location']}"
            seen[sig] += 1
        for sig, n in seen.most_common(10):
            lines.append(f'- `{sig}` × {n}')
        lines.append('')
        lines.append('Examples:')
        for e in items[:max_examples]:
            fn = Path(e.get('file', '')).name
            lines.append(f"- `{fn}:{e.get('line')}` — `{(e.get('source') or '')[:120]}`")
        lines.append('')
    Path(path).write_text('\n'.join(lines))


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

def fetch_source(source, dest, force=False):
    dest = Path(dest)
    if dest.exists():
        if not force:
            # allow re-running stages on an existing checkout (idempotent stages)
            return 'reused'
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if re.match(r'^(https?://|git@|ssh://)', source):
        rc, out, _ = sh(f'git clone --depth 1 "{source}" "{dest}"', timeout=600)
        if rc != 0:
            raise RuntimeError(f'git clone failed: {out[-500:]}')
        return 'cloned'
    src = Path(source).resolve()
    if not src.exists():
        raise RuntimeError(f'source not found: {source}')
    # local git repo -> clean HEAD snapshot; otherwise copy tree
    if (src / '.git').exists():
        dest.mkdir(parents=True, exist_ok=True)
        rc, out, _ = sh(f'git -C "{src}" archive HEAD | tar -x -C "{dest}"')
        if rc != 0:
            raise RuntimeError(f'git archive failed: {out[-500:]}')
        return 'archived-head'
    shutil.copytree(src, dest)
    return 'copied'


def port_mod(name, source, work_root='ports', out_root='out', force=False, max_rounds=6,
             build_jar=True, quiet=False):
    t_start = time.time()
    work_root = Path(work_root)
    out_root = Path(out_root)
    mod_dir = (ROOT / work_root / name).resolve() if not Path(work_root).is_absolute() else Path(work_root) / name
    reports = ROOT / 'reports' / name
    reports.mkdir(parents=True, exist_ok=True)
    summary = {'name': name, 'source': str(source), 'mod_dir': str(mod_dir), 'target': '26.3',
               'stages': {}, 'started': time.strftime('%Y-%m-%d %H:%M:%S')}

    def stage(key, **kw):
        summary['stages'][key] = kw
        if not quiet:
            extra = ' '.join(f'{k}={v}' for k, v in kw.items() if k not in ('log',) and not isinstance(v, (dict, list)))
            print(f'[{name}] {key}: {extra}')

    # 1) fetch
    try:
        how = fetch_source(source, mod_dir, force=force)
    except Exception as e:  # noqa: BLE001
        stage('fetch', status='FAILED', error=str(e))
        return finish(name, summary, reports, out_root, t_start)
    stage('fetch', status='ok', how=how)

    # 2) build files
    rc, out, secs = py([str(TOOLS / 'buildpatch.py'), '--mod-dir', str(mod_dir)])
    changed = []
    try:
        changed = json.loads(out.strip().split('\n')[-1]).get('changed', [])
    except Exception:  # noqa: BLE001
        pass
    stage('buildpatch', status='ok' if rc == 0 else 'FAILED', changed=changed, secs=secs)
    if rc != 0:
        stage('buildpatch', status='FAILED', output=out[-1500:])
        return finish(name, summary, reports, out_root, t_start)

    # 3) remap
    remap_json = reports / 'remap.json'
    rc, out, secs = py([str(TOOLS / 'mcremap.py'), '--src', str(mod_dir / 'src/main/java'), '--json', str(remap_json)])
    remap_stats = {}
    if remap_json.exists():
        remap_stats = json.loads(remap_json.read_text())
    stage('remap', status='ok' if rc == 0 else 'FAILED', secs=secs,
          **{k: v for k, v in remap_stats.items() if k not in ('changed', 'files')},
          files_changed=remap_stats.get('changed'))
    if rc != 0:
        stage('remap', status='FAILED', output=out[-1500:])

    # 4) access wideners
    aw_json = reports / 'awpatch.json'
    rc, out, secs = py([str(TOOLS / 'awpatch.py'), '--mod-dir', str(mod_dir), '--json', str(aw_json)])
    aw = json.loads(aw_json.read_text()) if aw_json.exists() else {}
    stats = aw.get('stats', {})
    stage('wideners', status='ok' if rc == 0 else 'FAILED', secs=secs,
          mapped=stats.get('mapped', 0), dropped=stats.get('dropped', 0), changed=len(aw.get('changed', [])))

    # 4b) mixin annotation / @Shadow fixer
    mixfix_json = reports / 'mixinfix.json'
    rc, out, secs = py([str(TOOLS / 'mixinfix.py'), '--src', str(mod_dir / 'src/main/java'),
                        '--json', str(mixfix_json)])
    mf = json.loads(mixfix_json.read_text()) if mixfix_json.exists() else {}
    stage('mixinfix', status='ok' if rc == 0 else 'FAILED', secs=secs,
          files_changed=mf.get('changed_files', 0),
          method_targets=mf.get('method_targets', 0), at_targets=mf.get('at_targets', 0),
          accessors=mf.get('accessors', 0), shadow_renames=mf.get('shadow_renames', 0),
          descriptor_updates=mf.get('desc_updates', 0), unresolved=mf.get('unresolved', 0))
    mixfix_unresolved = mf.get('unresolved_items', [])

    # 5) compile + repair loop
    repair_json = reports / 'repair.json'
    rc, out, secs = py([str(TOOLS / 'mcrepair.py'), '--mod-dir', str(mod_dir), '--max-rounds', str(max_rounds),
                        '--json', str(repair_json)], timeout=3600)
    rep = json.loads(repair_json.read_text()) if repair_json.exists() else {'status': 'ERROR', 'rounds': []}
    rounds = rep.get('rounds', [])
    final_errors = rounds[-1]['errors'] if rounds else None
    stage('repair', status=rep.get('status', 'ERROR'), secs=secs, rounds=len(rounds),
          errors_before=rounds[0]['errors'] if rounds else None, errors_after=final_errors,
          auto_fixes=sum(r.get('fixes', 0) for r in rounds),
          round_trace=[{'round': r['round'], 'errors': r['errors'], 'fixes': r.get('fixes', 0)} for r in rounds])
    compile_ok = rep.get('status') == 'COMPILE_OK'

    # 6) mixin verification
    mixin_json = reports / 'mixins.json'
    rc, out, secs = py([str(TOOLS / 'mixinverify.py'), '--src', str(mod_dir / 'src/main/java'), '--json', str(mixin_json)])
    mix = json.loads(mixin_json.read_text()) if mixin_json.exists() else []
    n_invalid = sum(1 for r in mix for f in r['findings'] if f['level'] == 'INVALID')
    n_cannot = sum(1 for r in mix for f in r['findings'] if f['level'] == 'CANNOT_VERIFY')
    stage('mixins', status='VALID' if n_invalid == 0 else 'INVALID', checked=len(mix), invalid=n_invalid,
          cannot_verify=n_cannot, secs=secs)

    # 7) build jar
    built_jar = None
    if compile_ok and build_jar:
        log = reports / 'build.log'
        rc, out, secs = sh(f'gradle --no-daemon --console=plain build -p "{mod_dir}"', timeout=1200, log=log)
        jars = [p for p in (mod_dir / 'build' / 'libs').glob('*.jar')
                if not p.name.endswith(('-sources.jar', '-dev.jar', '-javadoc.jar'))] if rc == 0 else []
        if jars:
            out_root.mkdir(parents=True, exist_ok=True)
            dest = out_root / jars[0].name
            shutil.copy(jars[0], dest)
            built_jar = str(dest)
        stage('jar', status='ok' if jars else 'FAILED', secs=secs, jar=built_jar,
              log=str(log.relative_to(ROOT)))
    else:
        stage('jar', status='skipped', reason='compile failed' if not compile_ok else 'disabled')

    # 8) residual errors + worklist
    last_log = reports / f'repair_round{len(rounds)}.log'
    errors = []
    if not compile_ok and last_log.exists():
        errors = parse_errors(last_log.read_text(errors='replace'))
        (reports / 'worklist.json').write_text(json.dumps(errors, indent=2))
        write_worklist_md(reports / 'worklist.md', errors)
        clusters = cluster_errors(errors)
        summary['worklist_clusters'] = {k: len(v) for k, v in sorted(clusters.items(), key=lambda kv: -len(kv[1]))
                                        if v}
        stage('worklist', status='ok', errors=len(errors), clusters=len(summary['worklist_clusters']),
              file=str((reports / 'worklist.md').relative_to(ROOT)))
    summary['residual_errors'] = len(errors)
    summary['mixinfix_unresolved'] = len(mixfix_unresolved)
    summary['compiled'] = compile_ok
    summary['mixins_valid'] = n_invalid == 0
    if compile_ok and built_jar and n_invalid == 0:
        summary['status'] = 'BUILT'
    elif compile_ok and built_jar:
        summary['status'] = 'BUILT_MIXIN_ISSUES'
    elif compile_ok:
        summary['status'] = 'COMPILED'
    else:
        summary['status'] = 'NEEDS_WORK'
    return finish(name, summary, reports, out_root, t_start)


def finish(name, summary, reports, out_root, t_start):
    summary['secs'] = round(time.time() - t_start, 1)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / 'port_summary.json').write_text(json.dumps(summary, indent=2))
    md = [f"# mcport report — {name}", '',
          f"- **Status:** `{summary.get('status')}`",
          f"- **Source:** `{summary.get('source')}`",
          f"- **Target:** Minecraft {summary.get('target')}",
          f"- **Time:** {summary.get('secs')}s", '',
          '## Stages', '', '| Stage | Status | Details |', '|---|---|---|']
    st = summary.get('stages', {})
    for key in ('fetch', 'buildpatch', 'remap', 'wideners', 'mixinfix', 'repair', 'mixins', 'jar', 'worklist'):
        if key not in st:
            continue
        d = dict(st[key])
        status = d.pop('status', '')
        details = ', '.join(f'{k}={v}' for k, v in d.items() if k not in ('round_trace', 'log'))
        md.append(f'| {key} | {status} | {details} |')
    if st.get('repair', {}).get('round_trace'):
        md += ['', '### Compile/repair rounds', '', '| Round | Errors | Auto-fixes |', '|---|---|---|']
        for r in st['repair']['round_trace']:
            md.append(f"| {r['round']} | {r['errors']} | {r['fixes']} |")
    if summary.get('worklist_clusters'):
        md += ['', '## Residual error clusters', '', '| API family | Errors |', '|---|---|']
        for k, v in summary['worklist_clusters'].items():
            md.append(f'| {k} | {v} |')
        md += ['', 'See `worklist.md` for grouped details and `worklist.json` for the full list.']
    md.append('')
    (reports / 'port_summary.md').write_text('\n'.join(md))
    print(f"[{name}] => {summary.get('status')}  "
          f"(compile_ok={summary.get('compiled')}, mixins_valid={summary.get('mixins_valid')}, "
          f"residual={summary.get('residual_errors')}, {summary.get('secs')}s)  "
          f"report: reports/{name}/port_summary.md")
    return summary


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    for nm in ('port',):
        p = sub.add_parser(nm)
        p.add_argument('--name', required=True)
        p.add_argument('--source', required=True)
        p.add_argument('--work-root', default='ports')
        p.add_argument('--out-root', default='out')
        p.add_argument('--force', action='store_true')
        p.add_argument('--max-rounds', type=int, default=6)
        p.add_argument('--no-build', action='store_true')
        p.add_argument('--quiet', action='store_true')
    b = sub.add_parser('batch')
    b.add_argument('--list', required=True, help='file with lines: name <whitespace> source')
    b.add_argument('--work-root', default='ports')
    b.add_argument('--out-root', default='out')
    b.add_argument('--force', action='store_true')
    b.add_argument('--max-rounds', type=int, default=6)
    args = ap.parse_args()

    if args.cmd == 'port':
        s = port_mod(args.name, args.source, args.work_root, args.out_root, args.force,
                     args.max_rounds, build_jar=not args.no_build, quiet=args.quiet)
        sys.exit({'BUILT': 0, 'BUILT_MIXIN_ISSUES': 2, 'COMPILED': 2}.get(s.get('status'), 3))

    results = []
    for line in Path(args.list).read_text().split('\n'):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        parts = line.split(None, 1)
        if len(parts) != 2:
            continue
        name, src = parts
        try:
            results.append(port_mod(name, src, args.work_root, args.out_root, args.force, args.max_rounds,
                                    quiet=False))
        except Exception as e:  # noqa: BLE001
            results.append({'name': name, 'status': 'ERROR', 'error': str(e)})
    print('\n=== batch summary ===')
    for r in results:
        print(f"{r.get('status', 'ERROR'):20} {r['name']:24} residual={r.get('residual_errors', '?')} "
              f"mixins_valid={r.get('mixins_valid', '?')} secs={r.get('secs', '?')}")
    (ROOT / 'reports' / 'batch_summary.json').write_text(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
