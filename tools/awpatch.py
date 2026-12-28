#!/usr/bin/env python3
"""Convert Fabric access wideners to 26.3 `accessWidener v2 official`.

Usage:
  python3 tools/awpatch.py --mod-dir work/<mod> [--json report.json]

Handles `named`/`intermediary` or already-`official` wideners:
  * remaps Yarn class names through the class map + ledger
  * remaps field/method names through the Yarn->Mojang member map
  * remaps class names inside descriptors
  * drops entries whose target does not exist in 26.3 (and reports them)
  * always writes header `accessWidener v2 official`

Idempotent: running it again on an already-converted file is a no-op.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcremap import Remapper, load_class_map, DEFAULT_INDEX, DEFAULT_CLASS_MAP, DEFAULT_MEMBER_MAP, DEFAULT_LEDGER
from mcrepair import SymbolIndex


def internal_for_dotted(dotted, index):
    """Resolve a dotted FQN (with $ nested or Outer.Inner) to an internal 26.3 name."""
    if dotted.replace('.', '/') in index:
        return dotted.replace('.', '/')
    parts = dotted.split('.')
    for cut in range(len(parts), 0, -1):
        prefix = '/'.join(parts[:cut])
        suffix = '$'.join(parts[cut:])
        cand = prefix + ('$' + suffix if suffix else '')
        if cand in index:
            return cand
    return None


class AWConverter:
    def __init__(self, index, class_map, member_map, ledger):
        self.index = index
        self.remapper = Remapper(index, class_map, member_map, dry_run=True,
                                 ledger_classes=set(ledger.get('class_renames', {})))
        self.member_map = member_map
        self.sidx = SymbolIndex(index, class_map, member_map)
        self.semantic_class = ledger.get('class_renames', {})
        self.semantic_members = ledger.get('member_renames', {})
        self.stats = {'mapped': 0, 'kept': 0, 'dropped': 0}
        self.report = []

    def map_class(self, name):
        """Map a class name (internal or dotted, possibly Yarn/Mojmap-1.21.5) -> internal 26.3."""
        dotted = name.replace('/', '.')
        # exact semantic ledger override
        if dotted in self.semantic_class:
            t = internal_for_dotted(self.semantic_class[dotted], self.index)
            if t:
                return t
        # already valid 26.3 name
        direct = internal_for_dotted(dotted, self.index)
        if direct:
            return direct
        # mechanical remap
        new = self.remapper.map_import_fqn(dotted)
        if new:
            t = internal_for_dotted(new, self.index)
            if t:
                return t
        return None

    def map_type_desc(self, desc, depth=0):
        """Remap all L...; class references inside a JVM type/method descriptor."""
        if depth > 8:
            return None

        def repl(m):
            inner = m.group(1)
            mapped = self.map_class(inner)
            return 'L' + mapped + ';' if mapped else None

        out = []
        i = 0
        while i < len(desc):
            c = desc[i]
            if c == 'L':
                j = desc.find(';', i)
                if j == -1:
                    return None
                inner = desc[i + 1:j]
                mapped = self.map_class(inner)
                if not mapped:
                    return None
                out.append('L' + mapped + ';')
                i = j + 1
            else:
                out.append(c)
                i += 1
        return ''.join(out)

    def map_member_name(self, orig_owner_dotted, member, kind):
        """Yarn->Mojang member name lookup (kind='m'|'f')."""
        # 1) Yarn internal key directly from the original (Yarn) name
        owner_internal = orig_owner_dotted.replace('.', '/')
        entry = self.member_map.get(owner_internal, {}).get(member)
        if entry:
            variants = entry if isinstance(entry[0], list) else [entry]
            want = 'm' if kind == 'm' else 'f'
            for var in variants:
                vk = var[1] if len(var) > 1 else 'm'
                if vk == want:
                    return var[0]
            return variants[0][0]
        # 2) semantic member renames keyed by 26.3 class internal name
        mapped_owner = self.map_class(orig_owner_dotted)
        if mapped_owner:
            sm = self.semantic_members.get(mapped_owner, {}).get(member)
            if sm:
                return sm[0] if isinstance(sm, (list, tuple)) else sm
        return None

    def convert_file(self, fp: Path):
        text = fp.read_text(errors='ignore')
        lines = text.split('\n')
        header_idx = None
        namespace = 'official'
        for i, l in enumerate(lines):
            s = l.strip()
            if not s or s.startswith('#'):
                continue
            m = re.match(r'^accessWidener\s+v\d+\s+(\w+)\s*$', s)
            if m:
                header_idx = i
                namespace = m.group(1)
            break
        if header_idx is None:
            return False
        # strip comments from directive lines, keep comments as separate trailing text? emit clean file
        body = []
        for l in lines[header_idx + 1:]:
            raw = l.split('#', 1)[0].strip()
            if not raw:
                continue
            parts = raw.split()
            if len(parts) < 3:
                body.append(raw)
                continue
            # support both `accessible class X` and `accessible\tclass\tX`
            action = parts[0]
            target_kind = parts[1]
            rec = {'line': raw, 'orig_header_ns': namespace}
            if target_kind == 'class' and len(parts) >= 3:
                orig = parts[2].replace('/', '.')
                mapped = self.map_class(orig)
                if not mapped:
                    self.stats['dropped'] += 1
                    rec.update(status='dropped', reason='class not found in 26.3')
                    self.report.append(rec)
                    continue
                rec['out'] = f'{action} class {mapped}'
            elif target_kind in ('field', 'method') and len(parts) >= 5:
                orig_owner, name, desc = parts[2], parts[3], parts[4]
                orig_owner_dotted = orig_owner.replace('/', '.')
                mapped_owner = self.map_class(orig_owner_dotted)
                if not mapped_owner:
                    self.stats['dropped'] += 1
                    rec.update(status='dropped', reason=f'owner {orig_owner} not found in 26.3')
                    self.report.append(rec)
                    continue
                kind = 'm' if target_kind == 'method' else 'f'
                new_desc = self.map_type_desc(desc)
                if not new_desc:
                    self.stats['dropped'] += 1
                    rec.update(status='dropped', reason=f'descriptor {desc} references unknown class')
                    self.report.append(rec)
                    continue
                # try original name first, then mapped name
                new_name = name
                if namespace != 'official':
                    mapped_name = self.map_member_name(orig_owner_dotted, name, kind)
                    if mapped_name:
                        new_name = mapped_name
                # validate in 26.3
                if kind == 'm':
                    ok = any(d == new_desc for _, n, d in self.sidx.methods(mapped_owner, new_name))
                else:
                    ok = any(d == new_desc for _, n, d in self.sidx.fields(mapped_owner, new_name))
                if not ok:
                    # maybe name unchanged is fine; already checked. drop.
                    self.stats['dropped'] += 1
                    rec.update(status='dropped',
                               reason=f'{target_kind} {mapped_owner}.{new_name}{new_desc} not found in 26.3')
                    self.report.append(rec)
                    continue
                rec['out'] = f'{action} {target_kind} {mapped_owner} {new_name} {new_desc}'
            else:
                # unknown directive: keep as-is
                rec['out'] = ' '.join(parts)
            self.stats['mapped'] += 1
            rec['status'] = 'mapped'
            body.append(rec['out'])
            self.report.append(rec)
        new_text = 'accessWidener v2 official\n\n' + '\n'.join(body) + '\n'
        if new_text != text:
            fp.write_text(new_text)
            return True
        return False

    def run(self, mod_dir: Path):
        mod_dir = Path(mod_dir)
        res = mod_dir / 'src' / 'main' / 'resources'
        files = []
        if res.exists():
            files = sorted(res.rglob('*.accesswidener'))
        changed = []
        for fp in files:
            if self.convert_file(fp):
                changed.append(str(fp))
        return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mod-dir', required=True)
    ap.add_argument('--index', default=str(DEFAULT_INDEX))
    ap.add_argument('--class-map', default=str(DEFAULT_CLASS_MAP))
    ap.add_argument('--member-map', default=str(DEFAULT_MEMBER_MAP))
    ap.add_argument('--ledger', default=str(DEFAULT_LEDGER))
    ap.add_argument('--json')
    args = ap.parse_args()

    index = json.loads(Path(args.index).read_text())
    class_map = load_class_map(args.class_map, args.ledger)
    member_map = json.loads(Path(args.member_map).read_text())
    ledger = json.loads(Path(args.ledger).read_text()) if Path(args.ledger).exists() else {}
    conv = AWConverter(index, class_map, member_map, ledger)
    changed = conv.run(Path(args.mod_dir))
    print(json.dumps({'changed': changed, 'stats': conv.stats}, indent=1))
    for rec in conv.report:
        if rec.get('status') == 'dropped':
            print('  DROPPED:', rec['line'], '--', rec['reason'])
    if args.json:
        Path(args.json).write_text(json.dumps({'changed': changed, 'report': conv.report}, indent=2))


if __name__ == '__main__':
    main()
