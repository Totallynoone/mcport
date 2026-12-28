#!/usr/bin/env python3
"""Static verifier for SpongePowered Mixin annotations against a target MC jar.

Usage:
  python3 tools/mixinverify.py --src <java-source-root> [--src ...] \
      [--index database/mcindex_26.3.json] [--jar database/client.jar] [--json out.json]

Checks, per @Mixin class:
  * @Mixin target class exists
  * @Shadow field / method exists (walking superclass chain for the target)
  * @Accessor field / @Invoker method exists
  * @Inject / @Redirect / @ModifyConstant / @ModifyReturnValue / @ModifyExpressionValue /
    @ModifyArg / @ModifyVariable / @WrapOperation / @ModifyReceiver / @WrapWithCondition
    method targets exist (name + optional descriptor)
  * @At INVOKE/FIELD anchor targets exist in the index AND appear in the target host
    method's bytecode (via cached javap -c)

Exit code 1 if any INVALID finding, 0 otherwise.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INDEX = ROOT / "database" / "mcindex_26.3.json"
DEFAULT_JAR = ROOT / "database" / "client.jar"
JAVAP_CACHE = ROOT / "cache" / "javap_26.3"

MIXIN_INJECTORS = {
    "Inject", "Redirect", "ModifyConstant", "ModifyVariable", "ModifyArg",
    "ModifyArgs", "ModifyReturnValue", "ModifyExpressionValue", "ModifyReceiver",
    "WrapOperation", "WrapWithCondition", "Overwrite",
}
AT_VALUES_NEEDING_ANCHOR = {"INVOKE", "FIELD", "INVOKE_ASSIGN", "NEW", "CONSTANT"}


# ---------------------------------------------------------------------------
# Java source scanning
# ---------------------------------------------------------------------------

def strip_comments_and_strings(text):
    """Replace comments with spaces and string/char literal contents with ''.
    Keeps offsets stable (same length) so we can still find annotation offsets."""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '/' and i + 1 < n and text[i + 1] == '/':
            j = text.find('\n', i)
            j = n if j == -1 else j
            for k in range(i, j):
                out[k] = ' '
            i = j
        elif c == '/' and i + 1 < n and text[i + 1] == '*':
            j = text.find('*/', i + 2)
            j = n if j == -1 else j + 2
            for k in range(i, j):
                if out[k] != '\n':
                    out[k] = ' '
            i = j
        elif c == '"':
            j = i + 1
            while j < n:
                if text[j] == '\\':
                    j += 2
                    continue
                if text[j] == '"':
                    break
                j += 1
            for k in range(i + 1, min(j, n)):
                if out[k] != '\n':
                    out[k] = ' '
            i = j + 1
        elif c == "'":
            j = i + 1
            while j < n:
                if text[j] == '\\':
                    j += 2
                    continue
                if text[j] == "'":
                    break
                j += 1
            i = j + 1
        else:
            i += 1
    return ''.join(out)


def find_balanced_paren(text, open_idx):
    """open_idx points at '('; returns index just past matching ')'."""
    depth = 0
    i = open_idx
    n = len(text)
    while i < n:
        c = text[i]
        if c == '"':
            i += 1
            while i < n:
                if text[i] == '\\':
                    i += 2
                    continue
                if text[i] == '"':
                    break
                i += 1
        elif c == "'":
            i += 1
            while i < n:
                if text[i] == '\\':
                    i += 2
                    continue
                if text[i] == "'":
                    break
                i += 1
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return n


def split_top(s, sep=','):
    """Split on top-level commas (outside strings/parens/braces/brackets)."""
    parts, buf = [], []
    depth = 0
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c in '"\'':
            quote = c
            buf.append(c)
            i += 1
            while i < n:
                buf.append(s[i])
                if s[i] == '\\' and i + 1 < n:
                    buf.append(s[i + 1])
                    i += 2
                    continue
                if s[i] == quote:
                    break
                i += 1
        elif c in '({[':
            depth += 1
            buf.append(c)
        elif c in ')}]':
            depth -= 1
            buf.append(c)
        elif c == sep and depth == 0:
            parts.append(''.join(buf).strip())
            buf = []
        else:
            buf.append(c)
        i += 1
    tail = ''.join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def parse_annotation_args(argstr):
    """Parse 'k = v, k2 = v2' or nested '@At(...)' into dict."""
    result = {}
    if argstr is None:
        return result
    for part in split_top(argstr):
        if not part:
            continue
        m = re.match(r'^(\w+)\s*=\s*(.*)$', part, re.S)
        if m:
            result[m.group(1)] = m.group(2).strip()
        else:
            # single value annotation (e.g. @At("HEAD"))
            result.setdefault('value', part.strip())
    return result


def parse_string_literal(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == '"' and v[-1] == '"':
        return v[1:-1]
    return None


def parse_string_array(v):
    v = v.strip()
    if v.startswith('{') and v.endswith('}'):
        inner = v[1:-1]
        return [parse_string_literal(p) for p in split_top(inner) if parse_string_literal(p) is not None]
    lit = parse_string_literal(v)
    return [lit] if lit is not None else []


def scan_annotations(text):
    """Yield dicts: {name, args(dict), start, end} for every annotation in text.
    text must already have comments/strings stripped for scanning "@" tokens,
    but we need raw text for args: we scan with stripped text and slice raw."""
    stripped = strip_comments_and_strings(text)
    out = []
    i, n = 0, len(stripped)
    while i < n:
        c = stripped[i]
        if c == '@':
            m = re.match(r'@([\w.]+)', stripped[i:])
            if m:
                name = m.group(1).split('.')[-1]
                j = i + m.end()
                while j < n and stripped[j] in ' \t\r\n':
                    j += 1
                if j < n and stripped[j] == '(':
                    end = find_balanced_paren(stripped, j)
                    raw_args = text[j + 1:end - 1]
                    stripped_args = stripped[j + 1:end - 1]
                    out.append({
                        'name': name, 'args': parse_annotation_args(raw_args),
                        'stripped_args': stripped_args,
                        'start': i, 'end': end,
                    })
                    i = end
                    continue
                out.append({'name': name, 'args': {}, 'stripped_args': '',
                            'start': i, 'end': j})
                i = j
                continue
        i += 1
    return out


def resolve_class_ref(type_expr, imports, index):
    """Resolve a Java type expression like 'Foo.Bar' / 'Foo' / 'a.b.Foo' to internal name."""
    t = type_expr.strip()
    if t.endswith('.class'):
        t = t[:-6].strip()
    if not t:
        return None
    # direct fully-qualified
    cand_fq = t.replace('.', '/')
    if cand_fq in index:
        return cand_fq
    # nested: Foo.Bar -> import of Foo then Bar as $Bar
    parts = t.split('.')
    head = parts[0]
    base = imports.get(head)
    if base:
        # Try all combinations of '.'->'/' vs nested '$' for the import itself
        segs = base.split('.')
        candidates = []
        # fully nested: a.b.C.D -> a/b/C$D
        for cut in range(len(segs), 0, -1):
            prefix = '/'.join(segs[:cut])
            suffix_inner = '$'.join(segs[cut:])
            full = prefix + ('$' + suffix_inner if suffix_inner else '')
            if len(parts) > 1:
                full = full + '$' + '$'.join(parts[1:])
            candidates.append(full)
        # plain path: a.b.C.D -> a/b/C/D (rare, nested package)
        candidates.append('/'.join(base.split('.')) + ('/' + '/'.join(parts[1:]) if len(parts) > 1 else ''))
        for cand in candidates:
            cand = cand.replace('$$', '$')
            if cand in index:
                return cand
    # try suffix match on simple name (last part)
    simple = parts[-1]
    matches = [k for k in index if k.rsplit('/', 1)[-1] == simple]
    if len(matches) == 1:
        return matches[0]
    # java.lang / external (e.g. AbstractWidget?) - try nested reference like CreativeModeInventoryScreen$SlotWrapper
    if len(parts) > 1:
        joined = '$'.join(parts)
        matches = [k for k in index if k.endswith('/' + joined)]
        if len(matches) == 1:
            return matches[0]
    return None


def parse_imports(text):
    imports = {}
    for m in re.finditer(r'(?m)^\s*import\s+(?:static\s+)?([\w.]+)\s*;', text):
        fq = m.group(1)
        imports[fq.rsplit('.', 1)[-1]] = fq
    return imports


# ---------------------------------------------------------------------------
# Index helpers
# ---------------------------------------------------------------------------

def lookup(cls, index):
    return index.get(cls)


def class_chain(cls, index):
    """Yield cls and its superclasses present in index."""
    seen = set()
    cur = cls
    while cur and cur not in seen:
        seen.add(cur)
        info = index.get(cur)
        if not info:
            break
        yield cur, info
        cur = info.get('super')


def find_method(cls, name, desc, index):
    """Return list of matching descriptors found walking the super chain (target first)."""
    hits = []
    for _c, info in class_chain(cls, index):
        for d in info['methods'].get(name, []):
            if desc is None or d == desc:
                hits.append(d)
    return hits


def find_field(cls, name, desc, index):
    hits = []
    for _c, info in class_chain(cls, index):
        if name in info['fields']:
            d = info['fields'][name]
            if desc is None or d == desc:
                hits.append(d)
    return hits


def parse_method_target(t):
    """Parse mixin method target: 'name' or 'name(desc)ret'. Return (name, desc|None)."""
    t = t.strip()
    m = re.match(r'^([\w$<>]+)(\(.*)$', t)
    if m:
        return m.group(1), m.group(2)
    return t, None


def parse_member_target(t):
    """Parse mixin @At target JVM reference:
    'Lowner;name(desc)ret' -> ('owner', 'name', 'desc')
    'Lowner;name:desc'     -> ('owner', 'name', 'desc', is_field=True)
    Returns dict or None."""
    t = t.strip()
    # member descriptor form: Lowner;name(desc)ret   or  Lowner;name:type
    m = re.match(r'^L([^;]+);([\w$<>]+)(\(.*)$', t)
    if m:
        name = m.group(2)
        rest = m.group(3)
        # rest is (args)ret
        close = rest.rfind(')')
        if close != -1:
            desc = rest[:close + 1] + rest[close + 1:]
            return {'owner': m.group(1), 'name': name, 'desc': desc, 'field': False}
    m = re.match(r'^L([^;]+);([\w$<>]+):(.+)$', t)
    if m:
        return {'owner': m.group(1), 'name': m.group(2), 'desc': m.group(3), 'field': True}
    return None


# ---------------------------------------------------------------------------
# javap bytecode anchors
# ---------------------------------------------------------------------------

_javap_mem = {}


def javap_class(fqcn_dotted, jar):
    if fqcn_dotted in _javap_mem:
        return _javap_mem[fqcn_dotted]
    JAVAP_CACHE.mkdir(parents=True, exist_ok=True)
    cache = JAVAP_CACHE / (fqcn_dotted + '.txt')
    txt = None
    if cache.exists() and cache.stat().st_size > 0 and cache.stat().st_mtime > jar.stat().st_mtime:
        txt = cache.read_text(errors='replace')
    if txt is None:
        cp = subprocess.run(
            ['javap', '-c', '-p', '-classpath', str(jar), fqcn_dotted],
            capture_output=True, text=True,
        )
        txt = cp.stdout or ''
        try:
            cache.write_text(txt)
        except OSError:
            pass
    _javap_mem[fqcn_dotted] = parse_javap(txt)
    return _javap_mem[fqcn_dotted]


def parse_javap(txt):
    """Return {method_name: [list of bytecode refs in each overload]}.
    Each ref string like 'java/util/Set.clear:()V' or 'net/.../Foo.bar:Z'."""
    result = {}
    lines = txt.split('\n')
    cur_name = None
    in_method = False
    header_re = re.compile(
        r'^  [\w<>\[\]\. ,$]+\([^;]*\).*;$'  # two-space indented signature ending with ;
    )
    for ln in lines:
        if ln.startswith('  ') and not ln.startswith('   ') and ln.rstrip().endswith(';') and '(' in ln:
            m = re.search(r'([\w$<>]+)\s*\(', ln)
            if m and ' class ' not in ln and ' enum ' not in ln:
                cur_name = m.group(1)
                result.setdefault(cur_name, [])
                in_method = True
                continue
        if ln.startswith('  ') and not ln.startswith('    ') and ln.rstrip().endswith(';') and '(' not in ln:
            in_method = False
            cur_name = None
            continue
        if in_method and cur_name and '//' in ln:
            ref = ln.split('//', 1)[1].strip()
            # 'Method owner.name:desc' / 'InterfaceMethod owner.name:desc' / 'Field owner.name:desc'
            m = re.match(r'^(?:Method|InterfaceMethod|Field)\s+(\S+)$', ref)
            if m:
                result[cur_name].append(m.group(1))
    return result


def check_anchor(cls_internal, host_name, target_desc, jar):
    """Verify an INVOKE/FIELD anchor exists in the bytecode of host method (any overload).

    target_desc is 'owner.name:desc' or 'owner.name(desc)ret' normalized by caller to
    'owner.name:desc'. javap omits the owner for same-class invokes and quotes
    constructor names ("<init>")."""
    fq = cls_internal.replace('/', '.')
    methods = javap_class(fq, jar)
    blocks = methods.get(host_name)
    if blocks is None:
        return None  # couldn't read bytecode; caller decides
    owner, _, rest = target_desc.partition('.')
    name, _, desc = rest.partition(':')
    variants = {f'{owner}.{name}:{desc}'}
    if owner == cls_internal:
        variants.add(f'{name}:{desc}')
    if name == '<init>':
        variants |= {f'{owner}."<init>":{desc}', f'"<init>":{desc}'}
    return any(ref in variants for ref in blocks)


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def extract_member_decl_after(text, pos):
    """After annotation(s), look ahead at raw text for the next member declaration.
    Returns (kind, name, type) where kind in field/method/class/unknown."""
    tail = text[pos:pos + 600]
    # skip whitespace and any further annotations (rough)
    t = tail.lstrip()
    while t.startswith('@'):
        m = re.match(r'@([\w.]+)', t)
        if not m:
            break
        t = t[m.end():].lstrip()
        if t.startswith('('):
            # skip balanced parens using a simple scan
            depth = 0
            i = 0
            while i < len(t):
                if t[i] == '(':
                    depth += 1
                elif t[i] == ')':
                    depth -= 1
                    if depth == 0:
                        i += 1
                        break
                i += 1
            t = t[i:].lstrip()
    # cut at first ; or {
    decl = re.split(r'[;{]', t, maxsplit=1)[0]
    decl = ' '.join(decl.split())
    if '(' in decl:
        m = re.search(r'([\w$]+)\s*\(', decl)
        return 'method', (m.group(1) if m else '?'), decl
    parts = decl.split()
    if parts:
        name = parts[-1]
        typ = ' '.join(parts[:-1])
        return 'field', name, typ
    return 'unknown', '?', decl


def verify_file(path, index, jar):
    text = path.read_text(errors='replace')
    anns = scan_annotations(text)
    imports = parse_imports(text)
    findings = []

    mixin_ann = None
    for a in anns:
        if a['name'] == 'Mixin':
            mixin_ann = a
            break
    if mixin_ann is None:
        return None  # not a mixin file

    # resolve @Mixin targets
    targets = []
    args = mixin_ann['args']
    if 'targets' in args:
        for s in parse_string_array(args['targets']):
            targets.append(('literal', s))
    val = args.get('value') or args.get('targets')
    if val:
        for part in split_top(val):
            if not part or part.startswith('"'):
                continue
            cls = resolve_class_ref(part, imports, index)
            if cls:
                targets.append(('class', cls))
            else:
                targets.append(('unresolved', part))

    result = {'file': str(path), 'targets': [], 'findings': []}

    for kind, t in targets:
        if kind == 'literal':
            # targets = "net.minecraft.Foo" string (for inner/anonymous classes)
            internal = t.replace('.', '/')
            if internal in index:
                targets[targets.index((kind, t))] = ('class', internal)
            else:
                result['findings'].append({
                    'level': 'INVALID', 'kind': 'mixin-target',
                    'msg': f'@Mixin(targets = "{t}") not found in index'})
                continue
        elif kind == 'unresolved':
            result['findings'].append({
                'level': 'INVALID', 'kind': 'mixin-target',
                'msg': f'@Mixin target class {t} not found in 26.3 index'})
            continue

    resolved_targets = [t for k, t in targets if k == 'class']
    result['targets'] = resolved_targets
    if not resolved_targets:
        if not result['findings']:
            result['findings'].append({'level': 'INVALID', 'kind': 'mixin-target',
                                       'msg': 'could not resolve @Mixin target class'})
        return result

    # map annotations -> member declarations
    for i, a in enumerate(anns):
        name = a['name']
        if name in ('Mixin',):
            continue
        if name not in MIXIN_INJECTORS and name not in ('Shadow', 'Accessor', 'Invoker', 'Unique', 'Final',
                                                         'Mutable', 'Constant', 'Local', 'Share', 'Pseudo'):
            continue
        if name in ('Unique', 'Final', 'Mutable', 'Constant', 'Local', 'Share', 'Pseudo'):
            continue
        line = text.count('\n', 0, a['start']) + 1

        if name == 'Shadow':
            kind, mname, mtype = extract_member_decl_after(text, a['end'])
            for tcls in resolved_targets:
                if kind == 'field':
                    hits = find_field(tcls, mname, None, index)
                    if not hits:
                        result['findings'].append({
                            'level': 'INVALID', 'kind': 'shadow-field', 'line': line,
                            'msg': f'@Shadow field "{mname}" not found in {tcls} or superclasses'})
                elif kind == 'method':
                    # build simple descriptor from declaration
                    hits = find_method(tcls, mname, None, index)
                    if not hits:
                        result['findings'].append({
                            'level': 'INVALID', 'kind': 'shadow-method', 'line': line,
                            'msg': f'@Shadow method "{mname}" not found in {tcls} or superclasses'})
            continue

        if name == 'Accessor':
            field = parse_string_literal(a['args'].get('value', ''))
            if field:
                for tcls in resolved_targets:
                    if not find_field(tcls, field, None, index):
                        result['findings'].append({
                            'level': 'INVALID', 'kind': 'accessor', 'line': line,
                            'msg': f'@Accessor("{field}") not found in {tcls} or superclasses'})
            continue

        if name == 'Invoker':
            meth = parse_string_literal(a['args'].get('value', ''))
            if meth:
                for tcls in resolved_targets:
                    if not find_method(tcls, meth, None, index):
                        result['findings'].append({
                            'level': 'INVALID', 'kind': 'invoker', 'line': line,
                            'msg': f'@Invoker("{meth}") not found in {tcls} or superclasses'})
            continue

        # injector family: check method target(s) and @At anchor(s)
        method_arg = a['args'].get('method') or a['args'].get('value')
        if name == 'Overwrite':
            kind, mname, _ = extract_member_decl_after(text, a['end'])
            for tcls in resolved_targets:
                if not find_method(tcls, mname, None, index):
                    result['findings'].append({
                        'level': 'INVALID', 'kind': 'overwrite', 'line': line,
                        'msg': f'@Overwrite method "{mname}" not found in {tcls}'})
            continue
        mtargets = parse_string_array(method_arg) if method_arg else []
        if not mtargets:
            # some annotations use @At only (e.g. @ModifyReturnValue(method=...)) - handled above
            pass
        anchor_infos = []
        at_expr = a['args'].get('at')
        if at_expr:
            for atm in re.finditer(r'@At\s*\(', at_expr):
                s_open = atm.end() - 1
                s_end = find_balanced_paren(at_expr, s_open)
                aargs = parse_annotation_args(at_expr[s_open + 1:s_end - 1])
                anchor_infos.append(aargs)

        seen = set()

        def add(level, kind, msg):
            key = (level, kind, msg)
            if key in seen:
                return
            seen.add(key)
            result['findings'].append({'level': level, 'kind': kind, 'line': line, 'msg': msg})

        def anchor_check(tcls, host_name):
            """Index-level + bytecode-level check of @At anchors (host_name None => index only)."""
            for ai in anchor_infos:
                aval = parse_string_literal(ai.get('value', ''))
                tgt = parse_string_literal(ai.get('target', ''))
                if not (aval in AT_VALUES_NEEDING_ANCHOR and tgt):
                    continue
                if not tgt.startswith('L'):
                    mem = parse_member_target('L' + tcls + ';' + tgt)
                else:
                    mem = parse_member_target(tgt)
                if not mem:
                    continue
                if mem['owner'] not in index:
                    if mem['owner'].startswith(('net/minecraft/', 'com/mojang/minecraft', 'com/mojang/blaze3d')):
                        add('INVALID', 'at-anchor-owner',
                            f'@At {aval} target owner L{mem["owner"]}; does not exist in 26.3')
                    else:
                        add('CANNOT_VERIFY', 'at-anchor-external',
                            f'@At {aval} target owner {mem["owner"]} is outside 26.3 client jar (external library)')
                    continue
                if mem['field']:
                    mfound = find_field(mem['owner'], mem['name'], mem['desc'], index)
                else:
                    mfound = find_method(mem['owner'], mem['name'], mem['desc'], index)
                target_txt = (f'L{mem["owner"]};{mem["name"]}:{mem["desc"]}' if mem['field']
                              else f'L{mem["owner"]};{mem["name"]}{mem["desc"]}')
                if not mfound:
                    add('INVALID', 'at-anchor', f'@At {aval} target {target_txt} not found in 26.3')
                    continue
                if host_name is None:
                    continue
                needle = f'{mem["owner"]}.{mem["name"]}:{mem["desc"]}'
                anchor_ok = check_anchor(tcls, host_name, needle, jar)
                if anchor_ok is False:
                    add('INVALID', 'at-anchor-bytecode',
                        f'@At {aval} target {needle} not present in bytecode of {tcls}.{host_name}')
                elif anchor_ok is None:
                    add('CANNOT_VERIFY', 'at-anchor-bytecode', f'no javap bytecode for {tcls}.{host_name}')

        for mt in mtargets:
            if mt is None:
                continue
            if '*' in mt:
                add('CANNOT_VERIFY', 'wildcard-method', f'{name} wildcard method target "{mt}"')
                continue
            mname, mdesc = parse_method_target(mt)
            ok_any = False
            for tcls in resolved_targets:
                hits = find_method(tcls, mname, mdesc, index)
                if hits:
                    ok_any = True
                    anchor_check(tcls, mname)
            if not ok_any:
                owners_txt = ', '.join(resolved_targets)
                add('INVALID', 'method-target',
                    f'{name} method target "{mt}" not found in {owners_txt} (or superclasses)')
                # still check anchors at index level for independent diagnostics
                for tcls in resolved_targets:
                    anchor_check(tcls, None)

    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', action='append', required=True)
    ap.add_argument('--index', default=str(DEFAULT_INDEX))
    ap.add_argument('--jar', default=str(DEFAULT_JAR))
    ap.add_argument('--json')
    ap.add_argument('--quiet', action='store_true')
    args = ap.parse_args()

    index = json.loads(Path(args.index).read_text())
    jar = Path(args.jar)
    results = []
    for src_root in args.src:
        for fp in sorted(Path(src_root).rglob('*.java')):
            try:
                r = verify_file(fp, index, jar)
            except Exception as e:  # noqa: BLE001
                r = {'file': str(fp), 'targets': [], 'findings': [
                    {'level': 'CANNOT_VERIFY', 'kind': 'parser', 'msg': f'{type(e).__name__}: {e}'}]}
            if r is not None:
                results.append(r)

    n_invalid = sum(1 for r in results for f in r['findings'] if f['level'] == 'INVALID')
    n_cannot = sum(1 for r in results for f in r['findings'] if f['level'] == 'CANNOT_VERIFY')
    if not args.quiet:
        for r in results:
            inv = [f for f in r['findings'] if f['level'] == 'INVALID']
            cnv = [f for f in r['findings'] if f['level'] == 'CANNOT_VERIFY']
            status = 'INVALID' if inv else ('CANNOT_VERIFY' if cnv else 'VALID')
            tgt = ','.join(r['targets']) or '?'
            print(f'{status:13} {Path(r["file"]).name:38} @Mixin({tgt})')
            for f in r['findings']:
                if f['level'] in ('INVALID', 'CANNOT_VERIFY'):
                    print(f'    [{f["level"]}] line {f.get("line", "?")}: {f["msg"]}')
    print(f'\n{n_invalid} INVALID findings, {n_cannot} CANNOT_VERIFY - checked {len(results)} mixin classes')
    if args.json:
        Path(args.json).write_text(json.dumps(results, indent=2))
    sys.exit(1 if n_invalid else 0)


if __name__ == '__main__':
    main()
