#!/usr/bin/env python3
"""Generic Yarn(1.21.5) -> Mojang(26.3) source remapper for Fabric mods.

Usage:
  python3 tools/mcremap.py --src work/<mod>/src/main/java [--dry-run] [--json report.json]

What it does, per .java file:
  1. Rewrites imports of Yarn classes using yarn_to_mojang_1.21.5.json; a rename is
     applied only when the target class exists in the 26.3 index (nested-class
     imports like Outer.Inner are resolved, including $ nesting).
  2. Rewrites body identifiers for the renamed simple class names.
  3. Renames member accesses (.member / ::member) using the Yarn->Mojang member map
     for the Yarn classes imported by that file; conflicts across imported classes
     are skipped (left for the compiler / repair loop).

It never touches strings or comments. Safe to run repeatedly.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INDEX = ROOT / "database/mcindex_26.3.json"
DEFAULT_CLASS_MAP = ROOT / "database/mappings/yarn_to_mojang_1.21.5.json"
DEFAULT_MEMBER_MAP = ROOT / "database/mappings/yarn_to_mojang_members_1.21.5.json"
DEFAULT_LEDGER = ROOT / "database" / "port_ledger.json"


# Member names too generic to rewrite safely without type resolution: collisions with
# JDK/Guava/mod-class members (Map.get, Set.of, String.formatted, ...). These are left
# for the compiler-driven repair loop, which has javac's inferred types + arities.
MEMBER_SKIP = {
    'equals', 'hashCode', 'toString', 'getClass', 'clone', 'notify', 'notifyAll', 'wait',
    'finalize', 'get', 'put', 'remove', 'add', 'addAll', 'removeAll', 'retainAll',
    'contains', 'containsAll', 'containsKey', 'containsValue', 'size', 'isEmpty', 'isNotEmpty',
    'clear', 'values', 'keySet', 'entrySet', 'forEach', 'stream', 'parallelStream', 'map',
    'flatMap', 'filter', 'collect', 'reduce', 'of', 'ofNullable', 'empty', 'copyOf', 'asList',
    'getOrDefault', 'putAll', 'computeIfAbsent', 'computeIfPresent', 'compute', 'merge',
    'replace', 'replaceAll', 'sort', 'subList', 'iterator', 'listIterator', 'hasNext', 'next',
    'spliterator', 'isPresent', 'orElse', 'orElseGet', 'orElseThrow', 'ifPresent', 'toList',
    'toArray', 'length', 'charAt', 'substring', 'split', 'join', 'format', 'formatted',
    'valueOf', 'values', 'name', 'ordinal', 'apply', 'accept', 'test', 'andThen', 'compose',
    'identity', 'requireNonNull', 'compare', 'compareTo', 'first', 'second', 'left', 'right',
    'key', 'value', 'getKey', 'getValue', 'setValue', 'getLeft', 'getRight', 'run', 'call',
    'close', 'reset', 'mark', 'read', 'write', 'id', 'type', 'kind', 'state', 'pos', 'x', 'y',
    'z', 'width', 'height', 'index', 'count', 'item', 'stack', 'slot', 'player', 'entity',
    'level', 'world', 'data', 'tag', 'list', 'set', 'strip', 'lines', 'chars', 'codePoints',
    'repeat', 'indent', 'transform',
}


def load_class_map(path, ledger_path=None):
    cm = json.loads(Path(path).read_text())
    if ledger_path and Path(ledger_path).exists():
        ledger = json.loads(Path(ledger_path).read_text())
        for y, m in ledger.get('class_renames', {}).items():
            cm[y] = m
    return cm


def mask_code(text):
    """Return text where comments/strings/chars are replaced by spaces (same length)."""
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
            for k in range(i + 1, min(j, n)):
                if out[k] != '\n':
                    out[k] = ' '
            i = j + 1
        else:
            i += 1
    return ''.join(out)


def replace_code_spans(text, spans):
    """Apply replacements on raw text given (start, end, replacement) spans in
    descending order. Spans are computed on the masked text."""
    for start, end, repl in sorted(spans, key=lambda s: s[0], reverse=True):
        text = text[:start] + repl + text[end:]
    return text


class Remapper:
    def __init__(self, index, class_map, member_map, dry_run=False, ledger_classes=None):
        self.index = index
        self.class_map = class_map
        self.ledger_classes = set(ledger_classes or ())
        # internal yarn name -> {yarn_member: [(mojang_member, kind, arity), ...]}
        # safe_member: only unambiguous, non-generic renames eligible for eager source rewriting
        self.member_map = {}
        self.safe_member = {}
        for k, v in member_map.items():
            d = {}
            safe = {}
            for yn, variants in v.items():
                if yn.startswith(('method_', 'field_', 'comp_')) or not variants:
                    continue
                if isinstance(variants[0], str):  # legacy flat [name, kind]
                    variants = [variants]
                norm = []
                for var in variants:
                    mn = var[0]
                    kind = var[1] if len(var) > 1 else 'm'
                    ar = var[2] if len(var) > 2 else None
                    norm.append((mn, kind, ar))
                d[yn] = norm
                targets = {mn for mn, _k, _a in norm}
                if yn in MEMBER_SKIP or len(targets) != 1:
                    continue
                new_n = next(iter(targets))
                if new_n != yn:
                    safe[yn] = new_n
            if d:
                self.member_map[k] = d
            if safe:
                self.safe_member[k] = safe
        self.dry_run = dry_run
        # nested Yarn classes grouped by their outer Yarn dotted class name
        self.nested_children = {}
        for k in class_map:
            last = k.rsplit('.', 1)[-1]
            if '$' in last:
                outer = k.rsplit('.', 1)[0] if '.' in k else k
                # handle package + Outer$Inner: outer key is everything before first $
                outer = k.split('$', 1)[0]
                inner = k[len(outer) + 1:]
                self.nested_children.setdefault(outer, []).append((inner, k))
        self.stats = {'files': 0, 'imports': 0, 'class_body': 0, 'members': 0,
                      'nested_body': 0, 'unmapped_imports': 0, 'ambiguous_members': 0}

    # -- class resolution ---------------------------------------------------
    def mojang_for(self, fq_dotted):
        """Resolve a Yarn dotted FQN to an existing 26.3 internal name, or None."""
        # try nested splitting from the right: a.b.Outer.Inner -> yarn name a.b.Outer.Inner or a.b.Outer$Inner
        cands = [fq_dotted]
        # progressively try Outer/Inner splits
        parts = fq_dotted.split('.')
        for cut in range(len(parts) - 1, 0, -1):
            outer = '.'.join(parts[:cut])
            if outer in self.class_map:
                inner = '$'.join(parts[cut:])
                cands = [self.class_map[outer] + '.' + inner.replace('$', '.'), self.class_map[outer] + '$' + inner]
                break
        else:
            pass
        best = None
        for cand in cands:
            target = self.class_map.get(cand, cand if cand == fq_dotted and fq_dotted in self.class_map else None)
            if target is None:
                # maybe cand itself is the mapped dotted result from the nested branch
                target = cand
            internal = target.replace('.', '/')
            if internal in self.index:
                return internal.replace('/', '.')
            if '$' in target:
                internal = target.replace('.', '/').replace('$', '$')
                if internal in self.index:
                    return internal.replace('/', '.')
        return None

    def _variants(self, fq):
        """All plausible Yarn class keys for a dotted import: exact plus
        Outer.Inner -> Outer$Inner variants for capitalised trailing segments."""
        variants = [fq]
        parts = fq.split('.')
        for k in range(1, min(4, len(parts))):
            tail = parts[-k:]
            if all(p[:1].isupper() for p in tail):
                variants.append('.'.join(parts[:-k]) + '$' + '$'.join(tail))
        return variants

    def map_import_fqn(self, fq):
        """Return new FQN (dotted) for an import, or None if unmapped/unknown."""
        result = self._map_import_fqn(fq)
        if result and '$' in result:
            # dotted form reads better in source: a.b.Outer.Inner (keep anonymous $1)
            segs = result.split('$')
            if all(s and not s[0].isdigit() for s in segs[1:]):
                result = '.'.join(segs)
        return result

    def _map_import_fqn(self, fq):
        # 0) explicit ledger renames are trusted even for non-Minecraft target libraries
        for v in self._variants(fq):
            if v in self.ledger_classes:
                return self.class_map[v]
        if fq in self.class_map:
            new = self.class_map[fq]
            if self._exists(new):
                return new
            # class may have been renamed again between mojang 1.21.5 and 26.3
            simple = new.rsplit('.', 1)[-1].split('$')[0]
            hits = [k for k in self.index if k.rsplit('/', 1)[-1] == simple]
            if len(hits) == 1:
                return hits[0].replace('/', '.').replace('$', '.')
            return None
        parts = fq.split('.')
        # 1) nested yarn class written with $ : a.b.Outer$Inner
        if '$' in fq:
            outer = fq.split('$', 1)[0]
            inner = fq.split('$', 1)[1]
            if outer in self.class_map:
                mapped_outer = self.class_map[outer]
                new = mapped_outer + '$' + inner
                if self._exists(new):
                    return new
                # nested class may have been renamed between 1.21.5 and 26.3:
                # adopt the renamed outer class if it exists and has nested classes
                mapped_outer_dotted = mapped_outer.replace('$', '.')
                mparts = mapped_outer_dotted.split('.')
                for cut in range(len(mparts), 0, -1):
                    base = '/'.join(mparts[:cut])
                    if base in self.index:
                        nested = sorted(k for k in self.index if k.startswith(base + '$'))
                        if len(nested) == 1 and '$' in mapped_outer_dotted:
                            # outer nested class renamed uniquely; keep its inner name
                            return nested[0].replace('/', '.').replace('$', '.')
                        break
        # 2) nested dotted yarn import: a.b.Outer.Inner
        for cut in range(len(parts) - 1, 0, -1):
            outer = '.'.join(parts[:cut])
            if outer in self.class_map:
                mapped_outer = self.class_map[outer]
                inner = '.'.join(parts[cut:])
                for sep in ('$', '.'):
                    new = mapped_outer + sep + inner.replace('.', sep)
                    if self._exists(new):
                        return new
                return None
        return None

    def map_static_import(self, fq):
        """Map `import static a.b.Class.member;` -> mapped class + mapped member."""
        parts = fq.split('.')
        for cut in range(len(parts) - 1, 0, -1):
            class_fq = '.'.join(parts[:cut])
            member = '.'.join(parts[cut:])
            mapped_class = self.map_import_fqn(class_fq)
            if not mapped_class:
                continue
            # member rename via Yarn member map (try the class key + nested variants)
            new_member = member
            if '.' not in member:
                for v in self._variants(class_fq):
                    yi = v.replace('.', '/')
                    sm = self.safe_member.get(yi)
                    if sm and member in sm:
                        new_member = sm[member]
                        break
            return mapped_class + '.' + new_member
        return None

    def _exists(self, fqn_dotted):
        if fqn_dotted.replace('.', '/') in self.index:
            return True
        # nested with $: a.b.C$D -> a/b/C$D (dots before last parts)
        parts = fqn_dotted.split('.')
        for cut in range(len(parts), 0, -1):
            base = '/'.join(parts[:cut])
            rest = '$'.join(parts[cut:])
            cand = base + ('$' + rest if rest else '')
            if cand in self.index:
                return True
        return False

    def dotted_to_internal(self, dotted):
        """Resolve a dotted class name (possibly with nested dots or $) to an index key."""
        if dotted is None:
            return None
        direct = dotted.replace('.', '/')
        if direct in self.index:
            return direct
        parts = dotted.split('.')
        for cut in range(len(parts) - 1, 0, -1):
            cand = '/'.join(parts[:cut]) + '$' + '$'.join(parts[cut:])
            if cand in self.index:
                return cand
        return None

    def yarn_internal(self, fq_dotted):
        """Map dotted yarn class FQN to internal yarn class name for member map lookup."""
        # member map keys are the Yarn internal names (yarn_to_mojang class map keys, internal)
        if fq_dotted in self.class_map:
            return fq_dotted.replace('.', '/')
        return fq_dotted.replace('.', '/')

    # -- per-file -----------------------------------------------------------
    def process_file(self, fp: Path):
        text = fp.read_text(errors='replace')
        masked = mask_code(text)
        spans = []
        renamed_short = {}
        imported_yarn_internal = []
        imported_specs = []  # (yarn_internal, old_short, new_short)
        nested_rules = {}  # old_outer_short -> [(old_segs_tuple, new_segs_tuple)]

        # 1) imports
        import_re = re.compile(r'(?m)^(\s*import\s+(?:static\s+)?)([\w.]+)(\s*;)')
        for m in import_re.finditer(masked):
            fq = m.group(2)
            is_static = ' static ' in m.group(1)
            if fq.startswith(('java.', 'javax.', 'com.google.', 'org.', 'it.unimi', 'com.llamalad7.',
                              'net.fabricmc.', 'dev.emi.', 'dev.architectury.', 'net.kyori.',
                              'com.terraformersmc.', 'me.shedaniel.', 'com.electronwill.')):
                continue
            if is_static:
                new_fq = self.map_static_import(fq)
            else:
                new_fq = self.map_import_fqn(fq)
            if new_fq is None:
                if fq in self.class_map:
                    self.stats['unmapped_imports'] += 1
                continue
            if new_fq != fq:
                spans.append((m.start(2), m.end(2), new_fq))
                self.stats['imports'] += 1
                if not is_static:
                    old_short = fq.rsplit('.', 1)[-1]
                    new_short = new_fq.rsplit('.', 1)[-1]
                    if old_short != new_short:
                        renamed_short.setdefault(old_short, new_short)
            # member renames only make sense for non-static imports of Yarn classes
            class_part = fq.rsplit('.', 1)[0] if is_static else fq
            if not is_static:
                yi = self.yarn_internal(fq)
                imported_yarn_internal.append(yi)
                imported_specs.append((yi, fq.rsplit('.', 1)[-1], (new_fq or fq).rsplit('.', 1)[-1]))
                # nested class renames for qualified references Outer.OldInner
                if '$' not in fq and fq in self.nested_children:
                    ni = self.dotted_to_internal(self.map_import_fqn(fq))
                    if ni:
                        for inner_path, nested_key in self.nested_children[fq]:
                            mapped_nested = self.map_import_fqn(nested_key)
                            nki = self.dotted_to_internal(mapped_nested) if mapped_nested else None
                            if not nki or not nki.startswith(ni + '$'):
                                continue
                            old_segs = tuple(inner_path.split('$'))
                            new_segs = tuple(nki[len(ni) + 1:].split('$'))
                            if old_segs != new_segs:
                                outer_short = fq.rsplit('.', 1)[-1]
                                nested_rules.setdefault(outer_short, []).append((old_segs, new_segs))

        # Lines that must never get class or member rewrites: package/import declarations
        header_spans = [(m.start(), m.end()) for m in re.finditer(
            r'(?m)^[ \t]*(?:package|import)\b[^;\n]*;', masked)]

        def in_header(pos):
            return any(a <= pos < b for a, b in header_spans)

        # 2) body class renames (whole word, on masked text; never in package/import lines)
        if renamed_short:
            for old, new in renamed_short.items():
                for m in re.finditer(r'(?<![\w$.])' + re.escape(old) + r'(?![\w])', masked):
                    if in_header(m.start()):
                        continue
                    spans.append((m.start(), m.end(), new))
                    self.stats['class_body'] += 1

        # 2b) nested class renames in qualified references: OldOuter.OldInner -> NewOuter.NewInner
        if nested_rules:
            for outer_short, rules in nested_rules.items():
                rules.sort(key=lambda r: -len(r[0]))
                pat = re.compile(r'(?<![\w$.])' + re.escape(outer_short) +
                                 r'((?:\.[A-Za-z_$][\w$]*)+)')
                for m in pat.finditer(masked):
                    if in_header(m.start()):
                        continue
                    segs = m.group(1)[1:].split('.')
                    for old_segs, new_segs in rules:
                        k = len(old_segs)
                        if tuple(segs[:k]) != old_segs:
                            continue
                        # emit spans only for changed inner segments
                        pos = m.start(1) + 1  # first segment starts after '.'
                        for i, seg in enumerate(segs):
                            seg_len = len(seg)
                            if i < k and new_segs[i] != seg:
                                spans.append((pos, pos + seg_len, new_segs[i]))
                                self.stats['nested_body'] += 1
                            pos += seg_len + 1  # skip '.'
                        break

        # 3) member renames for imported yarn classes (conservative, owner-aware)
        member_cands = {}
        class_member_maps = {}
        for yi, old_short, new_short in imported_specs:
            sm = self.safe_member.get(yi)
            if not sm:
                continue
            for old, new in sm.items():
                cur = member_cands.get(old)
                if cur is None:
                    member_cands[old] = new
                elif cur != new:
                    member_cands[old] = False
            class_member_maps.setdefault(old_short, {}).update(sm)
            class_member_maps.setdefault(new_short, {}).update(sm)
        member_cands = {k: v for k, v in member_cands.items() if v is not False}

        # 3a) class-qualified accesses: Identifier.of(  Identifier::of  -> per-class mapping
        if class_member_maps:
            for qual, cmap in class_member_maps.items():
                if not cmap:
                    continue
                qpat = re.compile(r'(?<![\w$])' + re.escape(qual) +
                                  r'\s*(\.|::)\s*([A-Za-z_$][\w$]*)')
                for m in qpat.finditer(masked):
                    if in_header(m.start()):
                        continue
                    oldm = m.group(2)
                    if oldm in cmap:
                        spans.append((m.start(2), m.end(2), cmap[oldm]))
                        self.stats['members'] += 1

        # 3b) instance accesses: .old / ::old (skip uppercase static qualifiers)
        if member_cands:
            for old, new in member_cands.items():
                for m in re.finditer(r'(?<=\.)' + re.escape(old) + r'(?![\w])', masked):
                    if in_header(m.start()):
                        continue
                    pre = masked[:m.start() - 1].rstrip()
                    qm = re.search(r'([A-Za-z_$][\w$]*)$', pre)
                    if qm and qm.group(1)[:1].isupper():
                        continue  # static/class-qualified: handled per-class in 3a
                    spans.append((m.start(), m.end(), new))
                    self.stats['members'] += 1
                for m in re.finditer(r'(?<=::)' + re.escape(old) + r'(?![\w])', masked):
                    if in_header(m.start()):
                        continue
                    pre = masked[:m.start() - 2].rstrip()
                    qm = re.search(r'([A-Za-z_$][\w$]*)$', pre)
                    if qm and qm.group(1)[:1].isupper():
                        continue
                    spans.append((m.start(), m.end(), new))
                    self.stats['members'] += 1

        if spans:
            new_text = replace_code_spans(text, spans)
            if new_text != text and not self.dry_run:
                fp.write_text(new_text)
            return new_text != text
        return False

    def run(self, src_root: Path):
        changed = 0
        for fp in sorted(src_root.rglob('*.java')):
            if self.process_file(fp):
                changed += 1
                self.stats['files'] += 1
        return changed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--index', default=str(DEFAULT_INDEX))
    ap.add_argument('--class-map', default=str(DEFAULT_CLASS_MAP))
    ap.add_argument('--member-map', default=str(DEFAULT_MEMBER_MAP))
    ap.add_argument('--ledger', default=str(DEFAULT_LEDGER))
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--json')
    args = ap.parse_args()

    index = json.loads(Path(args.index).read_text())
    class_map = load_class_map(args.class_map, args.ledger)
    member_map = json.loads(Path(args.member_map).read_text())
    ledger_classes = set()
    if args.ledger and Path(args.ledger).exists():
        ledger_classes = set(json.loads(Path(args.ledger).read_text()).get('class_renames', {}))
    r = Remapper(index, class_map, member_map, dry_run=args.dry_run, ledger_classes=ledger_classes)
    changed = r.run(Path(args.src))
    print(f"files changed: {changed}  stats: {r.stats}")
    if args.json:
        Path(args.json).write_text(json.dumps({'changed': changed, **r.stats}, indent=2))


if __name__ == '__main__':
    main()
