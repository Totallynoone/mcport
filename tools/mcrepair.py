#!/usr/bin/env python3
"""Compiler-driven auto-repair loop for ported Fabric mods (Yarn 1.21.x -> Minecraft 26.3).

Usage:
  python3 tools/mcrepair.py --mod-dir work/<mod>/src/main/java [--dry-run] [--json report.json]
  python3 tools/mcrepair.py --mod-dir work/<mod>/src/main/java --from-log reports/<mod>/compile.log   # dry analysis

Each round:
  1. runs `gradle --no-daemon --console=plain compileJava`
  2. parses javac errors
  3. applies ONLY high-confidence, index-validated fixes:
       - broken import            -> relocate class by unique simple name / nested class split
       - missing class in body    -> add import when the simple name is unique in 26.3
       - missing method/field     -> rename via the Yarn->Mojang member map, validated
                                     against the 26.3 symbol index (walking superclasses)
       - arity mismatch           -> resolve call-site arity via member map to an
                                     equivalent member name (e.g. CompoundTag.getString
                                     with optional fallback)
  4. snapshots sources; a round that does not reduce the error count is rolled back
  5. repeats until 0 errors, no automatic fixes remain, or max rounds reached

Everything not mechanically fixable is reported as a structured worklist
(`unresolved`) for the semantic repair ledger / a human.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_INDEX = ROOT / "database" / "mcindex_26.3.json"
DEFAULT_CLASS_MAP = ROOT / "database/mappings/yarn_to_mojang_1.21.5.json"
DEFAULT_MEMBER_MAP = ROOT / "database/mappings/yarn_to_mojang_members_1.21.5.json"
DEFAULT_LEDGER = ROOT / "database/port_ledger.json"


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
    'formatted',
}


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


def parse_imports(text):
    imports = {}
    for m in re.finditer(r'(?m)^\s*import\s+(?:static\s+)?([\w.]+)\s*;', text):
        fq = m.group(1)
        imports[fq.rsplit('.', 1)[-1]] = fq
    return imports


def resolve_simple(name, imports, idx):
    """Resolve simple or qualified type name to internal 26.3 class name."""
    name = name.split('<')[0].strip()
    if name in imports:
        fq = imports[name]
        cand = fq.replace('.', '/')
        if idx.class_exists(cand):
            return cand
        segs = fq.split('.')
        for cut in range(len(segs) - 1, 0, -1):
            c = '/'.join(segs[:cut]) + '$' + '$'.join(segs[cut:])
            if idx.class_exists(c):
                return c
    cand = name.replace('.', '/')
    if idx.class_exists(cand):
        return cand
    hits = idx.simple.get(name, [])
    if len(hits) == 1:
        return hits[0].replace('/', '.').replace('$', '.')
    return None


def count_found_args(detail):
    """Count call-site argument arity from javac detail [('required',...), ('found',...)].
    The number of (found) entries equals the actual argument count at the call site.
    Splits the found-value string by commas (respecting <...> nesting) to count args."""
    found = [v for k, v in detail if k == 'found']
    if not found:
        return 0
    # The found value is a comma-separated list of types, possibly with <...> nesting
    v = found[0]
    depth = 0
    commas = 0
    for c in v:
        if c == '<':
            depth += 1
        elif c == '>':
            depth -= 1
        elif c == ',' and depth == 0:
            commas += 1
    return commas + 1  # args = commas + 1


def arity(desc):
    inner = desc[1:desc.rfind(')')]
    count = 0
    i = 0
    while i < len(inner):
        c = inner[i]
        if c == '[':
            i += 1
            continue
        if c == 'L':
            i = inner.find(';', i) + 1
        else:
            i += 1
        count += 1
    return count


class SymbolIndex:
    def __init__(self, index, class_map=None, member_map=None):
        self.index = index
        self.class_map = class_map or {}
        self.member_map = member_map or {}
        self.simple = {}
        for cls in index:
            s = cls.rsplit('/', 1)[-1]
            self.simple.setdefault(s, []).append(cls)
            if '$' in s:
                inner = s.rsplit('$', 1)[-1]
                self.simple.setdefault(inner, []).append(cls)
        for k in self.simple:
            self.simple[k].sort()
        self.rev_class = {}
        for y, m in self.class_map.items():
            self.rev_class.setdefault(m, y)
        self.mojang_simple = {}
        for m, y in self.rev_class.items():
            self.mojang_simple.setdefault(m.rsplit('.', 1)[-1], []).append(y)

    def chain(self, cls):
        """BFS over class, superclasses and interfaces."""
        seen = set()
        queue = [cls]
        while queue:
            cur = queue.pop(0)
            if not cur or cur in seen:
                continue
            seen.add(cur)
            info = self.index.get(cur)
            if not info:
                continue
            yield cur, info
            sup = info.get('super')
            if sup:
                queue.append(sup)
            for itf in info.get('ifaces') or []:
                queue.append(itf)

    def methods(self, cls, name=None):
        out = []
        for owner, info in self.chain(cls):
            for mname, descs in info['methods'].items():
                if name is None or mname == name:
                    for d in descs:
                        out.append((owner, mname, d))
        return out

    def fields(self, cls, name=None):
        out = []
        for owner, info in self.chain(cls):
            for fname, desc in info['fields'].items():
                if name is None or fname == name:
                    out.append((owner, fname, desc))
        return out

    def class_exists(self, internal):
        return internal in self.index

    def yarn_classes_for(self, cls_internal):
        dotted = cls_internal.replace('/', '.')
        hits = []
        if dotted in self.class_map:
            hits.append(self.class_map[dotted])
        simple = dotted.rsplit('.', 1)[-1]
        for y in self.mojang_simple.get(simple, []):
            hits.append(y)
        return hits

    def map_member(self, cls_internal, old_name, want_kind=None):
        """Yarn->Mojang member mapping for old_name on class, validated in 26.3.

        Returns list of (new_name, kind) where kind is 'method' or 'field' and the
        member actually exists on the 26.3 class chain.
        """
        found = []
        for y_dotted in self.yarn_classes_for(cls_internal):
            y_internal = y_dotted.replace('.', '/')
            entry = self.member_map.get(y_internal, {}).get(old_name)
            if not entry:
                continue
            variants = entry if isinstance(entry[0], list) else [entry]
            for var in variants:
                new_name = var[0]
                kind_ch = var[1] if len(var) > 1 else 'm'
                kind = 'field' if kind_ch == 'f' else 'method'
                if want_kind and want_kind != kind:
                    continue
                if kind == 'method':
                    if self.methods(cls_internal, new_name):
                        found.append((new_name, kind))
                else:
                    if self.fields(cls_internal, new_name):
                        found.append((new_name, kind))
        # de-dup preserving order
        out = []
        for x in found:
            if x not in out:
                out.append(x)
        return out


def count_call_args(src: str) -> int:
    """Count actual call arguments in a source line, balancing parentheses and ignoring string literals.
    Returns the number of arguments (0 for method() with no args, 1 for method(x), etc.)."""
    depth = 0
    in_string = False
    escape = False
    arg_count = 0
    i = 0
    while i < len(src):
        c = src[i]
        if in_string:
            if escape:
                escape = False
            elif c == '\\':
                escape = True
            elif c == '"':
                in_string = False
            elif c == '\\':
                escape = True
            elif c == '"':
                in_string = False
        else:
            if c == '"':
                in_string = True
                escape = False
            elif c == '\\':
                escape = True
            elif c == '(':
                if depth == 0 and not in_string:
                    arg_count += 1
                depth += 1
            elif c == ')':
                if depth > 0 and not in_string:
                    depth -= 1
                    if depth == 0:
                        # arguments counted when depth returns to 0 after each arg
                        pass
        i += 1
    # Fix: if we saw parens but no commas at top level, it's method() with 0 args
    # The arg_count currently counts opening parens. Let's use a different approach:
    # Count commas at depth 0 (outside nested parens but inside method parens)
    depth = 0
    in_string = False
    commas = 0
    has_parens = False
    for c in src:
        if escape:
            escape = False
        elif c == '\\\\':
            escape = True
        elif c == '\"':
            in_string = not in_string
        elif c == '(' and not in_string:
            depth += 1
            has_parens = True
        elif c == ')' and not in_string:
            if depth > 0:
                depth -= 1
        elif c == ',' and not in_string and depth > 0:
            commas += 1
    if not has_parens:
        return 0
    return commas + 1 if commas > 0 or has_parens else 0


def parse_errors(log_text, mod_dir=None):
    """Return list of dicts(file, line, msg, source, symbol, location, symkind, detail)."""
    lines = log_text.split('\n')
    out = []
    i = 0
    n = len(lines)
    while i < n:
        m = re.match(r'^(.*?\.java):(\d+): error: (.*)$', lines[i])
        if not m:
            i += 1
            continue
        fpath, line_no, msg = m.group(1), int(m.group(2)), m.group(3).strip()
        source = lines[i + 1] if i + 1 < n else ''
        symbol = location = symkind = None
        detail = []
        j = i + 2
        while j < n and j < i + 14:
            ln = lines[j]
            if re.match(r'^(.*?\.java):(\d+): error: .*$', ln):
                break
            sm = re.match(r'^\s+symbol:\s+(.*)$', ln)
            lm = re.match(r'^\s+location:\s+(.*)$', ln)
            dm = re.match(r'^\s+(required|found):\s+(.*)$', ln)
            if sm:
                sym = sm.group(1).strip()
                if sym.startswith('class '):
                    symkind, symbol = 'class', sym[6:].strip()
                elif sym.startswith('interface '):
                    symkind, symbol = 'class', sym[10:].strip()
                elif sym.startswith('method '):
                    symkind, symbol = 'method', sym[7:].strip()
                elif sym.startswith('variable '):
                    symkind, symbol = 'variable', sym[9:].strip()
                elif sym.startswith('constructor '):
                    symkind, symbol = 'constructor', sym[12:].strip()
                else:
                    symkind, symbol = 'other', sym
            if lm:
                location = lm.group(1).strip()
            if dm:
                detail.append((dm.group(1), dm.group(2).strip()))
            j += 1
        out.append({
            'file': fpath, 'line': line_no, 'msg': msg, 'source': source.strip(),
            'symkind': symkind, 'symbol': symbol, 'location': location, 'detail': detail,
        })
        i = j
    # dedupe
    seen = set()
    uniq = []
    for e in out:
        key = (e['file'], e['line'], e['msg'], e['symbol'], e['location'])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(e)
    return uniq


# ---------------------------------------------------------------------------
# Fixers
# ---------------------------------------------------------------------------

def relocate_import(import_fq, idx):
    """Given a broken import FQN, propose a new FQN (dotted) or None."""
    segs = import_fq.split('.')
    # 1) nested-class relocation: a.b.Outer.Inner -> a/b/Outer$Inner (longest outer first)
    for cut in range(len(segs) - 1, 0, -1):
        cand = '/'.join(segs[:cut]) + '$' + '$'.join(segs[cut:])
        if idx.class_exists(cand):
            return cand.replace('/', '.').replace('$', '.')
    # 2) already valid path
    cand = '/'.join(segs)
    if idx.class_exists(cand):
        return import_fq
    simple = segs[-1]
    hits = idx.simple.get(simple, [])
    if len(hits) == 1:
        return hits[0].replace('/', '.').replace('$', '.')
    if len(hits) > 1:
        orig_pkg = segs[:-1]

        def score(h):
            hp = h.split('/')[:-1]
            k = 0
            while k < min(len(hp), len(orig_pkg)) and hp[k] == orig_pkg[k]:
                k += 1
            return k

        best = sorted(hits, key=score, reverse=True)
        if len(best) >= 2 and score(best[0]) > score(best[1]):
            return best[0].replace('/', '.').replace('$', '.')
    # 3) fully-qualified nested usage: a.b.Outer.Inner where Outer is in index
    if len(segs) >= 3:
        head = '/'.join(segs[:-2]) + '/' + segs[-2]
        if idx.class_exists(head):
            nested = head + '$' + simple
            if idx.class_exists(nested):
                return nested.replace('/', '.').replace('$', '.')
    return None


def apply_line_edit(path, line_no, old, new):
    fp = Path(path)
    if not fp.exists():
        return False
    lines = fp.read_text(errors='replace').split('\n')
    i = line_no - 1
    if i < 0 or i >= len(lines) or old not in lines[i]:
        return False
    lines[i] = lines[i].replace(old, new, 1)
    fp.write_text('\n'.join(lines))
    return True


def add_import(path, fq):
    fp = Path(path)
    text = fp.read_text(errors='replace')
    if f'import {fq};' in text:
        return False
    lines = text.split('\n')
    pos = 0
    for i, l in enumerate(lines[:80]):
        if l.startswith('package '):
            pos = i + 1
        if l.startswith('import '):
            pos = i + 1
    lines.insert(pos, f'import {fq};')
    fp.write_text('\n'.join(lines))
    return True


def _qual_allowed(qual, owner_simple):
    """A call-site qualifier is compatible with the resolved owner if it is the
    owner class itself, `this`, or a value expression (variable/field: lowercase)."""
    if qual is None:
        return True
    if owner_simple and qual == owner_simple:
        return True
    if qual == 'this':
        return True
    # variable-like (starts lowercase or _ or $) or nested/field access chain
    return bool(re.match(r'^[_$a-z]', qual))


def rename_identifier_on_line(text, old, new, line_idx, symbol_kind, owner_simple=None):
    """Rename `old` -> `new` ONLY on the error line, and only at member-access
    positions whose qualifier matches the resolved owner (or is a value expression).
    Returns (new_text, replaced_count)."""
    lines = text.split('\n')
    if not (0 <= line_idx < len(lines)):
        return text, 0
    line = lines[line_idx]
    count = 0

    if symbol_kind == 'method':
        # match optional qualifier:  qual.old(   qual::old   or bare old(
        pat = re.compile(r'(?:(?<![\w$])([A-Za-z_$][\w$]*)\s*(\.|::)\s*)?(?<![\w$])' + re.escape(old) + r'(?=\s*[(:])')

        def repl(m):
            nonlocal count
            qual = m.group(1)
            if qual is not None and not _qual_allowed(qual, owner_simple):
                return m.group(0)
            count += 1
            if qual is not None:
                return f'{qual}{m.group(2)}{new}'
            return new
        line2 = pat.sub(repl, line)
    else:
        # field access: require explicit member-access qualifier `.old` or `::old`
        pat = re.compile(r'(?:(?<![\w$])([A-Za-z_$][\w$]*)\s*(\.|::)\s*)(?<![\w$])' + re.escape(old) + r'(?![\w$])')

        def repl(m):
            nonlocal count
            qual = m.group(1)
            if not _qual_allowed(qual, owner_simple):
                return m.group(0)
            count += 1
            return f'{qual}{m.group(2)}{new}'
        line2 = pat.sub(repl, line)
    if count:
        lines[line_idx] = line2
    return '\n'.join(lines), count


class Repairer:
    def __init__(self, mod_dir, idx: SymbolIndex, apply=True):
        self.mod_dir = Path(mod_dir)
        self.idx = idx
        self.apply = apply
        self.applied = []
        self.unresolved = []

    def fix_error(self, e, file_cache):
        f = e['file']
        fp = Path(f)
        if not fp.exists():
            for cand in (self.mod_dir / f, self.mod_dir / 'src/main/java' / f):
                if cand.exists():
                    fp = cand
                    break
        if not fp.exists():
            return None
        if fp not in file_cache:
            file_cache[fp] = fp.read_text(errors='replace')
        text = file_cache[fp]
        imports = parse_imports(text)
        msg, src = e['msg'], e['source']

        # --- arity-mismatch on a named method call: `method X in class Y cannot be
        #     applied to given types` (CompoundTag getString/getInt/put/get, etc.).
        #     Use javac detail's `found:` count as the call-site arity, then find
        #     a member map entry with matching arity.
        mm = re.match(r'^method (.+) in (?:class|interface|enum|record) (.+) cannot be applied to given types;?$', msg)
        if mm:
            mname = mm.group(1)
            cls_name = mm.group(2)
            # get call-site arity from javac detail
            argc = count_found_args(e.get('detail', []))
            cls = resolve_simple(cls_name.split('<')[0], imports, self.idx)
            if cls is not None:
                cands = []
                for new_name, _kind in self.idx.map_member(cls, mname, want_kind='method'):
                    if new_name in cands:
                        continue
                    # check arity: does this method have the right number of params?
                    overloads = self.idx.methods(cls, new_name)
                    if any(arity(d) == argc for _, _, d in overloads):
                        cands.append(new_name)
                if len(cands) == 1:
                    new_name = cands[0]
                    text2, n = rename_identifier_on_line(text, mname, new_name, e['line'] - 1, 'method',
                                                          owner_simple=cls_name.split('<')[0].split('.')[-1])
                    if n:
                        if self.apply:
                            fp.write_text(text2)
                            file_cache.pop(fp, None)
                        return {'fix': 'rename-method-arity', 'file': str(fp), 'line': e['line'],
                                'old': mname, 'new': new_name, 'owner': cls, 'callsites': n,
                                'reason': 'arity mismatch resolved via member map'}
                else:
                    self.unresolved.append(e)
                    return None
            self.unresolved.append(e)
            return None

        # --- no suitable method found for mulPose(Quaternionf) on PoseStack ->
        #     rotate(Axis, angle) is the 26.3 equivalent for Axis rotation helpers.
        #     Only handled when javac's detail shows Quaternionf as offending type.
        if msg.startswith('no suitable method found for mulPose('):
            # Use detail to check for Quaternionf type
            detail_args = [a for k, a in e.get('detail', [])]
            has_quaternion = any('Quaternion' in a for a in detail_args)
            # Also check source text for Axis references
            has_axis_ref = 'Axis' in src
            if has_quaternion or has_axis_ref:
                text2, n = rename_identifier_on_line(text, 'mulPose', 'rotate', e['line'] - 1, 'method',
                                                      owner_simple='PoseStack')
                if n:
                    if self.apply:
                        fp.write_text(text2)
                        file_cache.pop(fp, None)
                    return {'fix': 'mulPose-to-rotate', 'file': str(fp), 'line': e['line'],
                            'old': 'mulPose', 'new': 'rotate', 'callsites': n,
                            'reason': '26.3 PoseStack.rotate(Axis,float) replaces mulPose(Quaternionf)'}

        # --- isClientSide moved from a public method to a private field on 26.3
        #     Level. Keep call-site `.isClientSide` working by using the public
        #     accessor method that still exists on the class chain.
        if 'isClientSide has private access in Level' in msg:
            text2, n = rename_identifier_on_line(text, 'isClientSide', 'isClientSide()', e['line'] - 1, 'method',
                                                  owner_simple='Level')
            if n:
                if self.apply:
                    fp.write_text(text2)
                    file_cache.pop(fp, None)
                return {'fix': 'isClientSide-getter', 'file': str(fp), 'line': e['line'],
                        'old': 'isClientSide', 'new': 'isClientSide()', 'callsites': n,
                        'reason': 'Level.isClientSide public method accessor for private field'}

        def relocate_import_line(fq_in_src):
            m = re.search(r'import\s+(?:static\s+)?([\w.]+)\s*;', src)
            if not m:
                return None
            fq = m.group(1)
            new_fq = relocate_import(fq, self.idx)
            if new_fq and new_fq != fq:
                ok = apply_line_edit(fp, e['line'], fq, new_fq) if self.apply else True
                if ok:
                    file_cache.pop(fp, None)
                    return {'fix': 'relocate-import', 'file': str(fp), 'line': e['line'],
                            'old': fq, 'new': new_fq}
            return None

        # --- broken package on an import line ---
        if msg.startswith('package ') and msg.endswith(' does not exist') and 'import ' in src:
            fx = relocate_import_line(src)
            if fx:
                return fx

        # --- cannot find symbol: class ---
        if msg == 'cannot find symbol' and e['symkind'] == 'class' and e['symbol']:
            sym = e['symbol']
            if 'import ' in src and src.startswith('import'):
                fx = relocate_import_line(src)
                if fx:
                    return fx
            loc = e['location'] or ''
            # (b) type usage in body: resolve via Outer.Inner or unique simple name
            target = None
            if '.' in sym:
                base = resolve_simple(sym.split('.', 1)[0], imports, self.idx)
                if base:
                    nested = base + '$' + sym.split('.', 1)[1].replace('.', '$')
                    if self.idx.class_exists(nested):
                        target = nested
            if target is None:
                hits = self.idx.simple.get(sym, [])
                if len(hits) == 1:
                    target = hits[0]
            if target and not (loc.startswith('package ')):
                # no import needed if referenced by its simple name inside its own package or as Outer.Inner
                if '.' in sym and resolve_simple(sym.split('.', 1)[0], imports, self.idx):
                    outer = sym.split('.', 1)[0]
                    inner_simple = sym.split('.', 1)[1]
                    if self.apply:
                        text2 = re.sub(r'(?<![\w$])' + re.escape(sym) + r'(?![\w$])', outer + '.' + inner_simple, text, count=1)
                        fp.write_text(text2)
                        file_cache.pop(fp, None)
                    return None
                fq = target.replace('/', '.').replace('$', '.')
                # nested class: import the outer class if inner simple name is used
                if '$' in target:
                    fq = target.replace('/', '.').replace('$', '.')
                if self.apply:
                    add_import(fp, fq)
                    file_cache.pop(fp, None)
                return {'fix': 'add-import', 'file': str(fp), 'line': e['line'],
                        'old': sym, 'new': fq, 'shifts_lines': True}
            self.unresolved.append(e)
            return None

        # --- cannot find symbol: method ---
        if msg == 'cannot find symbol' and e['symkind'] == 'method' and e['symbol']:
            sm = re.match(r'^([\w$]+)\((.*)\)$', e['symbol'])
            if not sm:
                self.unresolved.append(e)
                return None
            mname, args = sm.group(1), sm.group(2)
            argc = 0 if not args.strip() else args.count(',') + 1
            loc = e['location'] or ''
            lm = re.search(r'(?:class|interface|enum|record|type)\s+([\w.$]+)', loc)
            if not lm and loc.startswith('variable '):
                lm = re.search(r'of type\s+([\w.$]+)', loc)
            if not lm:
                self.unresolved.append(e)
                return None
            owner_simple = lm.group(1).split('<')[0].split('.')[-1]
            cls = resolve_simple(lm.group(1).split('<')[0], imports, self.idx)
            if cls is None:
                self.unresolved.append(e)
                return None
            # candidate via Yarn->Mojang member map, validated on the 26.3 class chain
            cands = []
            for new_name, kind in self.idx.map_member(cls, mname, want_kind='method'):
                if new_name in cands:
                    continue
                overloads = self.idx.methods(cls, new_name)
                if any(arity(d) == argc for _, _, d in overloads):
                    cands.append(new_name)
            if len(cands) != 1:
                # if the same method name exists with a different arity -> signature change
                if self.idx.methods(cls, mname):
                    e = dict(e, symkind='signature')
                self.unresolved.append(e)
                return None
            new_name = cands[0]
            text2, n = rename_identifier_on_line(text, mname, new_name, e['line'] - 1, 'method',
                                                  owner_simple=owner_simple)
            if n == 0:
                self.unresolved.append(e)
                return None
            if self.apply:
                fp.write_text(text2)
                file_cache.pop(fp, None)
            return {'fix': 'rename-method', 'file': str(fp), 'line': e['line'],
                    'old': mname, 'new': new_name, 'owner': cls, 'callsites': n}

        # --- cannot find symbol: variable (field) ---
        if msg == 'cannot find symbol' and e['symkind'] == 'variable' and e['symbol']:
            v = e['symbol']
            loc = e['location'] or ''
            lm = re.search(r'(?:class|interface|enum|record|type)\s+([\w.$]+)', loc)
            if not lm and loc.startswith('variable '):
                lm = re.search(r'of type\s+([\w.$]+)', loc)
            if not lm:
                self.unresolved.append(e)
                return None
            owner_simple = lm.group(1).split('<')[0].split('.')[-1]
            cls = resolve_simple(lm.group(1).split('<')[0], imports, self.idx)
            if cls is None:
                self.unresolved.append(e)
                return None
            cands = []
            for n, _ in self.idx.map_member(cls, v, want_kind='field'):
                if n not in cands:
                    cands.append(n)
            if len(cands) != 1:
                self.unresolved.append(e)
                return None
            new_name = cands[0]
            text2, n = rename_identifier_on_line(text, v, new_name, e['line'] - 1, 'variable',
                                                  owner_simple=owner_simple)
            if n == 0:
                self.unresolved.append(e)
                return None
            if self.apply:
                fp.write_text(text2)
                file_cache.pop(fp, None)
            return {'fix': 'rename-field', 'file': str(fp), 'line': e['line'],
                    'old': v, 'new': new_name, 'owner': cls, 'callsites': n}

        self.unresolved.append(e)
        return None

    def apply_round(self, errors, max_fixes=500):
        file_cache = {}
        fixes = []
        line_shift_files = set()
        seen = set()
        for e in errors:
            if len(fixes) >= max_fixes:
                break
            key = (e['file'], e['line'], e['msg'], e['symbol'], e['location'])
            if key in seen:
                continue
            seen.add(key)
            if e['file'] in line_shift_files:
                continue
            fx = self.fix_error(e, file_cache)
            if fx:
                fixes.append(fx)
                if fx.get('shifts_lines'):
                    line_shift_files.add(e['file'])
        return fixes


# ---------------------------------------------------------------------------
# Compile + loop
# ---------------------------------------------------------------------------

def run_compile(mod_dir, log_path):
    cmd = ('source "$HOME/projects/mcport/env.sh" && gradle --no-daemon --console=plain '
           f'compileJava -p "{mod_dir}"')
    cp = subprocess.run(['bash', '-c', cmd], capture_output=True, text=True)
    out = cp.stdout + cp.stderr
    Path(log_path).parent.mkdir(parents=True, exist_ok=True)
    Path(log_path).write_text(out)
    return cp.returncode, out


def summarize_errors(errors):
    from collections import Counter
    kinds = Counter()
    for e in errors:
        m = e['msg']
        if m == 'cannot find symbol':
            kinds[f"cannot find symbol ({e.get('symkind')})"] += 1
        else:
            kinds[m.split(':')[0][:70]] += 1
    return dict(kinds.most_common(25))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mod-dir', required=True)
    ap.add_argument('--index', default=str(DEFAULT_INDEX))
    ap.add_argument('--class-map', default=str(DEFAULT_CLASS_MAP))
    ap.add_argument('--member-map', default=str(DEFAULT_MEMBER_MAP))
    ap.add_argument('--max-rounds', type=int, default=6)
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--from-log')
    ap.add_argument('--json')
    args = ap.parse_args()

    mod_dir = Path(args.mod_dir).resolve()
    cmap = json.loads(Path(args.class_map).read_text()) if Path(args.class_map).exists() else {}
    ledger_path = ROOT / 'database' / 'port_ledger.json'
    if ledger_path.exists():
        cmap.update(json.loads(ledger_path.read_text()).get('class_renames', {}))
    idx = SymbolIndex(
        json.loads(Path(args.index).read_text()),
        cmap,
        json.loads(Path(args.member_map).read_text()) if Path(args.member_map).exists() else {},
    )

    if args.from_log:
        errs = parse_errors(Path(args.from_log).read_text(errors='replace'), mod_dir)
        rep = Repairer(mod_dir, idx, apply=False)
        fixes = rep.apply_round(errs)
        print(f"parsed {len(errs)} errors, {len(fixes)} mapping-validated fixes, {len(rep.unresolved)} unresolved")
        for fx in fixes[:40]:
            print('  FIX', fx['fix'], Path(fx['file']).name, fx['line'], fx['old'], '->', fx['new'])
        print('unresolved by kind:', json.dumps(summarize_errors(rep.unresolved), indent=1))
        if args.json:
            Path(args.json).write_text(json.dumps({'fixes': fixes, 'unresolved': rep.unresolved}, indent=2))
        return

    report = {'mod': mod_dir.name, 'rounds': []}
    backup = ROOT / 'cache' / 'repair-backup' / mod_dir.name
    prev_count = None
    status = 'MAX_ROUNDS'
    for rnd in range(1, args.max_rounds + 1):
        log_path = ROOT / 'reports' / mod_dir.name / f'repair_round{rnd}.log'
        rc, out = run_compile(mod_dir, log_path)
        errs = parse_errors(out)
        print(f"round {rnd}: rc={rc} errors={len(errs)}")
        report['rounds'].append({'round': rnd, 'exit': rc, 'errors': len(errs)})
        if rc == 0 and not errs:
            status = 'COMPILE_OK'
            break
        if prev_count is not None and len(errs) >= prev_count:
            if backup.exists():
                shutil.rmtree(mod_dir / 'src' / 'main' / 'java')
                shutil.copytree(backup, mod_dir / 'src' / 'main' / 'java')
            print(f"round {rnd}: no progress ({prev_count} -> {len(errs)}), rolled back")
            report['rounds'][-1]['rolled_back'] = True
            status = 'NO_PROGRESS'
            break
        prev_count = len(errs)
        if backup.exists():
            shutil.rmtree(backup)
        shutil.copytree(mod_dir / 'src' / 'main' / 'java', backup)
        rep = Repairer(mod_dir, idx, apply=not args.dry_run)
        fixes = rep.apply_round(errs)
        print(f"round {rnd}: auto-fixes={len(fixes)} unresolved={len(rep.unresolved)}")
        report['rounds'][-1]['fixes'] = len(fixes)
        report['rounds'][-1]['unresolved'] = len(rep.unresolved)
        report['rounds'][-1]['unresolved_kinds'] = summarize_errors(rep.unresolved)
        report['rounds'][-1]['sample_fixes'] = fixes[:40]
        if args.dry_run or not fixes:
            if not fixes:
                report['unresolved'] = rep.unresolved
                report['unresolved_kinds'] = summarize_errors(rep.unresolved)
            status = 'NEEDS_WORK'
            break
    report['status'] = status
    if args.json:
        Path(args.json).write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k not in ('rounds', 'unresolved')}, indent=1))


if __name__ == '__main__':
    main()