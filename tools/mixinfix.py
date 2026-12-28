#!/usr/bin/env python3
"""Fix SpongePowered Mixin annotation strings / @Shadow members after Yarn->26.3 remap.

Usage:
  python3 tools/mixinfix.py --src <java-source-root> [--dry-run] [--json report.json]

What it fixes (all validated against the 26.3 symbol index):
  * @Mixin(targets = "...") class strings
  * injector `method = "..."` targets and descriptors
  * @At(value="INVOKE"/"FIELD"/..., target="Lowner;name(desc)ret" or `owner/Name.name(desc)ret`)
  * @Accessor("field") / @Invoker("method") strings, and value-less @Accessor/@Invoker
    (inserts an explicit string when the derived name was renamed)
  * @Shadow / @Overwrite member declarations (renames declaration + usages inside the mixin)

Member names are resolved through:
  1. direct existence on the 26.3 target class/superclass/interface chain
  2. Yarn->Mojang 1.21.5 member map (reverse class map -> Yarn class -> member)
  3. curated database/port_ledger.json `member_renames` (26.3 renames)

Anything ambiguous or unmapped is left untouched and reported in `unresolved`.
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'tools'))

from mcremap import (Remapper, load_class_map, DEFAULT_INDEX, DEFAULT_CLASS_MAP,
                     DEFAULT_MEMBER_MAP, DEFAULT_LEDGER)  # noqa: E402
from mixinverify import (strip_comments_and_strings, find_balanced_paren, split_top,
                         scan_annotations, parse_string_literal, parse_imports,
                         resolve_class_ref, extract_member_decl_after,
                         MIXIN_INJECTORS)  # noqa: E402

EXTERNAL_PREFIXES = (
    'java/', 'javax/', 'com/google/', 'org/', 'it/unimi/', 'com/llamalad7/',
    'net/fabricmc/', 'dev/', 'com/terraformersmc/', 'me/shedaniel/', 'com/electronwill/',
    'net/kyori/', 'com/mojang/serialization/', 'com/mojang/datafixers/',
    'com/mojang/brigadier/', 'com/mojang/authlib/', 'com/mojang/logging/',
)


def count_params(desc):
    """Count parameters in a JVM method descriptor."""
    if not desc or not desc.startswith('('):
        return None
    inner = desc[1:desc.find(')')] if ')' in desc else desc[1:]
    n, i = 0, 0
    while i < len(inner):
        c = inner[i]
        if c == '[':
            i += 1
            continue
        if c == 'L':
            j = inner.find(';', i)
            if j == -1:
                break
            i = j + 1
            n += 1
            continue
        i += 1
        n += 1
    return n


def depluralize_remove_prefix(name, prefixes):
    for p in prefixes:
        if name.startswith(p) and len(name) > len(p):
            rest = name[len(p):]
            return rest[0].lower() + rest[1:]
    return None


def join_dotted_java(v):
    return '"' + v.replace('\\', '\\\\').replace('"', '\\"') + '"'


def parse_body_args_spans(body):
    """Parse annotation body into {key: (start, end)} spans relative to body.
    Keys without '=' use key 'value'."""
    parts = []
    i, n = 0, len(body)
    depth = 0
    start = 0
    in_str = None
    while i < n:
        c = body[i]
        if in_str:
            if c == '\\':
                i += 2
                continue
            if c == in_str:
                in_str = None
            i += 1
            continue
        if c in '"\'':
            in_str = c
        elif c in '({[':
            depth += 1
        elif c in ')}]':
            depth -= 1
        elif c == ',' and depth == 0:
            parts.append((start, i))
            start = i + 1
        i += 1
    parts.append((start, n))
    out = {}
    for ps, pe in parts:
        part = body[ps:pe]
        # find top-level '='
        j, d, ins, eq = 0, 0, None, None
        while j < len(part):
            ch = part[j]
            if ins:
                if ch == '\\':
                    j += 2
                    continue
                if ch == ins:
                    ins = None
            elif ch in '"\'':
                ins = ch
            elif ch in '({[':
                d += 1
            elif ch in ')}]':
                d -= 1
            elif ch == '=' and d == 0:
                eq = j
                break
            j += 1
        if eq is not None:
            key = part[:eq].strip()
            vs, ve = ps + eq + 1, pe
        else:
            key = 'value'
            vs, ve = ps, pe
        while vs < ve and body[vs] in ' \t\r\n':
            vs += 1
        while ve > vs and body[ve - 1] in ' \t\r\n':
            ve -= 1
        if key not in out:
            out[key] = (vs, ve)
    return out


def find_string_literals(s):
    """Return [(start, end, raw_inner)] for Java string literals in s."""
    out = []
    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == '/':
            if s.startswith('//', i):
                j = s.find('\n', i)
                i = n if j == -1 else j
                continue
            if s.startswith('/*', i):
                j = s.find('*/', i + 2)
                i = n if j == -1 else j + 2
                continue
        if c == '"':
            j = i + 1
            buf = []
            while j < n:
                ch = s[j]
                if ch == '\\' and j + 1 < n:
                    buf.append(s[j:j + 2])
                    j += 2
                    continue
                if ch == '"':
                    break
                buf.append(ch)
                j += 1
            out.append((i, j + 1, ''.join(buf)))
            i = j + 1
            continue
        i += 1
    return out


def unescape_java(raw):
    # enough for identifiers/descriptors (no unicode escapes expected)
    return raw.replace('\\"', '"').replace('\\\\', '\\')


def _desc_params(desc):
    """Split a JVM method descriptor into parameter type tokens."""
    if not desc or not desc.startswith('(') or ')' not in desc:
        return []
    inner = desc[1:desc.find(')')]
    out = []
    i, n = 0, len(inner)
    while i < n:
        start = i
        while i < n and inner[i] == '[':
            i += 1
        if i < n and inner[i] == 'L':
            j = inner.find(';', i)
            if j == -1:
                break
            i = j + 1
        else:
            i += 1
        out.append(inner[start:i])
    return out


class Unresolved(Exception):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


class MixinFixer:
    def __init__(self, index, class_map_raw, remapper, member_map, ledger, dry_run=False):
        self.index = index
        self.remapper = remapper
        self.member_map = member_map
        self.ledger_members = ledger.get('member_renames', {})
        self.dry_run = dry_run
        self.chain_cache = {}
        # reverse: 26.3 internal class -> [yarn internal class names]
        self.rev = {}
        for y in sorted(class_map_raw):
            if 'package-info' in y:
                continue
            m = self.remapper._map_import_fqn(y)
            if not m:
                continue
            mi = self.to_internal(m)
            if mi:
                self.rev.setdefault(mi, []).append(y.replace('.', '/'))
        self.stats = {'files': 0, 'method_targets': 0, 'at_targets': 0, 'accessors': 0,
                      'mixins': 0, 'shadow_renames': 0, 'desc_updates': 0,
                      'unresolved': 0}
        self.unresolved = []
        self.changes = []

    # ------------------------------------------------------------------ names
    def to_internal(self, dotted):
        if not dotted:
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

    def map_internal_class(self, internal):
        """Map a Yarn internal class name (or already-26.3 one) to 26.3 internal."""
        if internal in self.index:
            return internal
        dotted = internal.replace('/', '.')
        res = self.remapper._map_import_fqn(dotted)
        if res:
            ti = self.to_internal(res)
            if ti:
                return ti
        return None

    def full_chain(self, cls):
        if cls in self.chain_cache:
            return self.chain_cache[cls]
        out, seen, q = [], set(), [cls]
        while q:
            c = q.pop(0)
            if not c or c in seen or c not in self.index:
                continue
            seen.add(c)
            out.append(c)
            info = self.index[c]
            sup = info.get('super')
            if sup:
                q.append(sup)
            for i in info.get('ifaces') or []:
                q.append(i)
        self.chain_cache[cls] = out
        return out

    # ---------------------------------------------------------------- members
    def _hits(self, chain, name, kind=None, desc=None, argc=None):
        """Return list of (class, name, desc, 'm'|'f') matching on this chain."""
        hits = []
        for c in chain:
            info = self.index.get(c)
            if not info:
                continue
            if kind in (None, 'f') and name in info['fields']:
                d = info['fields'][name]
                if desc is None or d == desc:
                    hits.append((c, name, d, 'f'))
            if kind in (None, 'm'):
                for d in info['methods'].get(name, []):
                    if desc is not None and d != desc:
                        continue
                    if argc is not None and count_params(d) != argc:
                        continue
                    hits.append((c, name, d, 'm'))
        return hits

    def _ledger_lookup(self, chain, name, kind):
        out = []
        for c in chain:
            led = self.ledger_members.get(c)
            if led and name in led:
                new_name, lk = led[name]
                if kind is None or lk == kind:
                    out.append(new_name)
        return out

    def resolve_member(self, targets, name, kind=None, desc=None, argc=None,
                       allow_arity_change=False):
        """Resolve a Yarn member name (and optional descriptor already remapped to 26.3
        class names) on the 26.3 chains of `targets`.

        Returns (new_name, new_desc_or_None, changed, note). Raises Unresolved."""
        chains = [self.full_chain(t) for t in targets]

        def hits_any(chs, nm, kd, ds=None):
            return [h for ch in chs for h in self._hits(ch, nm, kd, desc=ds)]

        # Fast path: the name (and descriptor if given) is already valid in 26.3.
        if desc is None:
            if any(self._hits(ch, name, kind, argc=argc) for ch in chains):
                return name, None, False, ''
        else:
            if hits_any(chains, name, kind, ds=desc):
                return name, desc, False, ''

        # Candidate names from: ledger, member map (+ledger), identity on chain.
        cands = set()
        for ch in chains:
            for n in self._ledger_lookup(ch, name, kind):
                cands.add(n)
            for c in ch:
                for y in self.rev.get(c, ()):
                    d = self.member_map.get(y)
                    if not d or name not in d:
                        continue
                    variants = d[name] if isinstance(d[name][0], list) else [d[name]]
                    for var in variants:
                        m1 = var[0]
                        k = var[1] if len(var) > 1 else 'm'
                        ar = var[2] if len(var) > 2 else None
                        if kind is not None and k != kind:
                            continue
                        # only trust variant with compatible arity when both known
                        if argc is not None and ar is not None and ar != argc:
                            continue
                        # ledger on the 1.21.5 mojang name
                        for n in self._ledger_lookup(ch, m1, k):
                            cands.add(n)
                        if any(self._hits(ch2, m1, k) for ch2 in chains):
                            cands.add(m1)
            if desc is not None and self._hits(ch, name, kind):
                cands.add(name)  # identity rename, descriptor changed

        valid = []
        for cn in sorted(cands):
            if any(self._hits(ch, cn, kind) for ch in chains):
                valid.append(cn)
        if not valid:
            raise Unresolved(f'no 26.3 target for {name!r} (candidates: {sorted(cands) or "none"})')

        if desc is None:
            if len(valid) > 1:
                raise Unresolved(f'ambiguous {name!r} -> {valid}')
            cn = valid[0]
            return cn, None, cn != name, ('renamed' if cn != name else '')

        # Resolve descriptor against the actual 26.3 member(s).
        if kind == 'f':
            # exact descriptor match wins
            exact = [cn for cn in valid
                     if desc in {h[2] for h in hits_any(chains, cn, 'f')}]
            if len(exact) == 1:
                cn = exact[0]
                return cn, desc, cn != name, ('renamed' if cn != name else '')
            if len(exact) > 1:
                raise Unresolved(f'ambiguous field {name!r} for descriptor {desc} -> {exact}')
            if len(valid) == 1:
                cn = valid[0]
                descs = sorted({h[2] for h in hits_any(chains, cn, 'f')})
                if len(descs) == 1:
                    return cn, descs[0], True, 'field-type-updated'
                raise Unresolved(f'field {cn!r} descriptor {desc} not found (have {descs})')
            raise Unresolved(f'ambiguous field {name!r} -> {valid}')

        # method: exact descriptor match first
        exact = [cn for cn in valid if desc in {h[2] for h in hits_any(chains, cn, 'm')}]
        if len(exact) == 1:
            cn = exact[0]
            return cn, desc, cn != name, ('renamed' if cn != name else '')
        if len(exact) > 1:
            raise Unresolved(f'ambiguous method {name!r} for descriptor {desc} -> {exact}')

        target_params = _desc_params(desc)
        target_arity = argc if argc is not None else len(target_params)
        scored = []
        for cn in valid:
            descs = sorted({h[2] for h in hits_any(chains, cn, 'm')})
            for d in descs:
                dp = _desc_params(d)
                if len(dp) != target_arity:
                    continue
                score = sum(1 for a, b in zip(dp, target_params) if a == b)
                scored.append((score, cn, d))
        scored.sort(key=lambda x: (-x[0], x[1], x[2]))
        if scored:
            best = scored[0]
            second = scored[1] if len(scored) > 1 else None
            if second is None or best[0] > second[0]:
                if best[0] >= 1 or len(scored) == 1:
                    return best[1], best[2], True, 'desc-updated'
            raise Unresolved(f'method {name!r} descriptor {desc} has no unique 26.3 overload '
                             f'(candidates: {[(s, c, d) for s, c, d in scored[:4]]})')
        # arity changed: only safe if a single overload exists in total
        all_descs = sorted({(cn, h[2]) for cn in valid for h in hits_any(chains, cn, 'm')})
        if len(all_descs) == 1 and allow_arity_change:
            cn, d = all_descs[0]
            return cn, d, True, 'desc-updated'
        raise Unresolved(f'method {name!r} descriptor {desc} not found '
                         f'(overloads: {sorted({d for _, d in all_descs})})')

    # ------------------------------------------------------------- descriptors
    def remap_desc(self, desc):
        """Remap Yarn class names inside a JVM descriptor. Returns (new_desc, unresolved)."""
        out = []
        unresolved = []
        i, n = 0, len(desc)
        while i < n:
            c = desc[i]
            if c == 'L':
                j = desc.find(';', i)
                if j == -1:
                    out.append(desc[i:])
                    break
                cls = desc[i + 1:j]
                mapped = self.map_internal_class(cls)
                if mapped:
                    out.append('L' + mapped + ';')
                else:
                    out.append(desc[i:j + 1])
                    if not cls.startswith(EXTERNAL_PREFIXES):
                        unresolved.append(cls)
                i = j + 1
            else:
                out.append(c)
                i += 1
        return ''.join(out), unresolved

    # ------------------------------------------------------------- target fixes
    def _fix_member_target(self, targets, name, kind, desc_str=None, owner=None,
                           allow_arity_change=False):
        """Resolve name (+ JVM descriptor string) on owner or targets.
        Returns (new_name, new_desc_or_None, changed). Raises Unresolved."""
        desc26 = None
        if desc_str is not None:
            desc26, unres = self.remap_desc(desc_str)
            if unres:
                raise Unresolved(f'descriptor has unmapped classes: {unres}')
        tlist = [owner] if owner else targets
        return self.resolve_member(tlist, name, kind, desc=desc26, argc=count_params(desc_str),
                                   allow_arity_change=allow_arity_change)

    def fix_method_target(self, s, targets):
        """Fix one mixin `method` target string. Returns (new_s, changed, note)."""
        orig = s
        # split top-level ';' (Mixin allows "a;b" lists)
        pieces = []
        buf, depth = [], 0
        for ch in s:
            if ch == '(':
                depth += 1
            elif ch == ')':
                depth = max(0, depth - 1)
            if ch == ';' and depth == 0:
                pieces.append(''.join(buf))
                buf = []
            else:
                buf.append(ch)
        pieces.append(''.join(buf))
        out_pieces = []
        notes = []
        changed = False
        for piece in pieces:
            lead = piece[:len(piece) - len(piece.lstrip())]
            trail = piece[len(piece.rstrip()):]
            core = piece.strip()
            if not core:
                out_pieces.append(piece)
                continue
            new_core, ch, note = self._fix_one_method_target(core, targets)
            if ch:
                changed = True
                if note:
                    notes.append(note)
            out_pieces.append(lead + new_core + trail)
        return ';'.join(out_pieces), changed, ','.join(notes)

    def _fix_one_method_target(self, core, targets):
        # owner-qualified JVM form: Lowner;name(desc)ret
        m = re.match(r'^L([^;]+);(.*)$', core)
        if m:
            owner_in, rest = m.group(1), m.group(2)
            owner = self.map_internal_class(owner_in)
            if not owner:
                if owner_in.startswith(EXTERNAL_PREFIXES):
                    return core, False, ''
                raise Unresolved(f'method target owner {owner_in} not mapped')
            name, desc = self._split_member_rest(rest)
            new_name, new_desc, changed, note = self._fix_member_target(
                targets, name, 'm', desc, owner=owner)
            if new_desc is None:
                new_rest = new_name
            else:
                new_rest = new_name + new_desc
            new_core = f'L{owner};{new_rest}'
            owner_changed = owner != owner_in
            desc_changed = (new_desc is not None and desc is not None and new_desc != desc)
            return new_core, changed or owner_changed or desc_changed, note
        if '(' in core:
            close = core.find('(')
            name, desc = core[:close], core[close:]
            # maybe array/prefix? Mixin method targets are simple names
            if not re.match(r'^[\w$<>]+$', name):
                raise Unresolved(f'unrecognized method target {core!r}')
            new_name, new_desc, changed, note = self._fix_member_target(targets, name, 'm', desc)
            new_core = new_name if new_desc is None else new_name + new_desc
            desc_changed = (new_desc is not None and new_desc != desc)
            return new_core, changed or desc_changed or new_core != core, note
        if not re.match(r'^[\w$<>]+$', core):
            raise Unresolved(f'unrecognized method target {core!r}')
        new_name, _nd, changed, note = self._fix_member_target(targets, core, 'm', None)
        return new_name, changed, note

    @staticmethod
    def _split_member_rest(rest):
        """Split 'name(args)ret' or 'name:desc' into (name, desc_with_syntax)."""
        if rest.startswith('<init>') or rest.startswith('<clinit>'):
            idx = rest.find('(')
            if idx != -1:
                return rest[:idx], rest[idx:]
            idx = rest.find(':')
            return (rest[:idx], rest[idx:]) if idx != -1 else (rest, None)
        if ':' in rest and ('(' not in rest or rest.find(':') < rest.find('(')):
            name, _, fdesc = rest.partition(':')
            return name, ':' + fdesc
        idx = rest.find('(')
        if idx != -1:
            return rest[:idx], rest[idx:]
        return rest, None

    def fix_anchor_target(self, tgt, targets):
        """Fix a mixin @At target string. Returns (new_tgt, changed, note)."""
        t = tgt.strip()
        lead = tgt[:len(tgt) - len(tgt.lstrip())]
        trail = tgt[len(tgt.rstrip()):]
        m = re.match(r'^L([^;]+);(.*)$', t)
        if m:
            owner_in, rest = m.group(1), m.group(2)
            owner = self.map_internal_class(owner_in)
            if not owner:
                if owner_in.startswith(EXTERNAL_PREFIXES):
                    return tgt, False, ''
                raise Unresolved(f'@At owner {owner_in} not mapped')
            body = rest
            is_field = False
            name, desc = self._split_member_rest(body)
            if desc and desc.startswith(':'):
                is_field = True
                desc = desc[1:]
            elif desc and desc.startswith('('):
                desc = desc
            elif desc is None:
                is_field = False
            kind = 'f' if is_field else 'm'
            new_name, new_desc, changed, note = self._fix_member_target(
                targets, name, kind, desc, owner=owner, allow_arity_change=True)
            if is_field:
                new_rest = f'{new_name}:{new_desc if new_desc is not None else desc}'
            else:
                new_rest = new_name + (new_desc if new_desc is not None else '')
            new_core = f'L{owner};{new_rest}'
            ch = changed or owner != owner_in or (new_desc is not None and desc is not None and new_desc != desc)
            return lead + new_core + trail, ch, note
        # non-JVM-desc form: owner/Class.member(desc)ret  or owner/Class.member:desc
        m = re.match(r'^([\w/$]+)\.([\w$<>]+)(\(.*|:.+)$', t)
        if m:
            owner_in, name, rest = m.group(1), m.group(2), m.group(3)
            owner = self.map_internal_class(owner_in)
            if not owner:
                if owner_in.startswith(EXTERNAL_PREFIXES):
                    return tgt, False, ''
                raise Unresolved(f'@At owner {owner_in} not mapped')
            if rest.startswith(':'):
                kind, desc = 'f', rest[1:]
            else:
                kind, desc = 'm', rest
            new_name, new_desc, changed, note = self._fix_member_target(
                targets, name, kind, desc, owner=owner, allow_arity_change=True)
            new_desc = new_desc if new_desc is not None else desc
            new_core = f'L{owner};{new_name}{":" if kind == "f" else ""}{new_desc}'
            return lead + new_core + trail, True, note
        # constant target or anything else: leave
        return tgt, False, ''

    def fix_member_name_string(self, value, targets, kind):
        new, _nd, changed, note = self._fix_member_target(targets, value, kind, None)
        return new, changed, note

    # ---------------------------------------------------------- text utilities
    def _line(self, text, pos):
        return text.count('\n', 0, pos) + 1

    def _unres(self, path, text, pos, kind, name, targets, reason):
        self.unresolved.append({
            'file': str(path), 'line': self._line(text, pos), 'kind': kind,
            'name': name, 'targets': targets, 'reason': reason,
        })

    def _apply_spans(self, text, spans):
        spans = sorted(spans, key=lambda s: s[0], reverse=True)
        # drop/guard overlaps
        last_start = None
        out = text
        for start, end, repl in spans:
            if last_start is not None and end > last_start:
                continue  # overlaps a later span (should not happen)
            out = out[:start] + repl + out[end:]
            last_start = start
        return out

    def _collect_member_rename(self, masked, old, new, kind, decl_span, skip_spans):
        """Collect spans renaming a @Shadow/@Overwrite member inside the mixin class.
        Returns list of (start, end, new) or raises Unresolved on local shadowing."""
        spans = []
        for m in re.finditer(r'(?<![\w$])' + re.escape(old) + r'(?![\w$])', masked):
            start, end = m.start(), m.end()
            if any(a <= start < b for a, b in skip_spans):
                continue
            if decl_span and decl_span[0] <= start < decl_span[1]:
                spans.append((start, end, new))
                continue
            # qualifier check
            pre = masked[:start]
            qm = re.search(r'(\.|::)\s*$', pre)
            if qm:
                if qm.group(1) == '.':
                    before = pre[:qm.start()].rstrip()
                    if not re.search(r'\b(?:this|super)$', before):
                        continue
                spans.append((start, end, new))
                continue
            # bare occurrence
            if kind == 'm':
                # is it followed by '(' (call or declaration)?
                if re.match(r'\s*\(', masked[end:end + 4]):
                    # determine declaration vs call
                    if self._is_method_decl(masked, start, old):
                        continue  # handler/local method declaration with same name
                spans.append((start, end, new))
            else:
                # field: check local variable/parameter declaration collision
                if self._looks_like_var_decl(masked, start, end):
                    raise Unresolved(f'local variable/param named {old!r} shadows @Shadow field')
                spans.append((start, end, new))
        return spans

    @staticmethod
    def _is_method_decl(masked, start, name):
        m = re.match(re.escape(name) + r'\s*\(', masked[start:])
        if not m:
            return False
        open_idx = start + m.end() - 1
        end = find_balanced_paren(masked, open_idx)
        rest = masked[end:end + 60].lstrip()
        if rest.startswith('{') or rest.startswith('throws'):
            return True
        before = masked[max(0, start - 120):start]
        return bool(re.search(r'[\w$>\]]\s+$', before)) and rest.startswith(';') and not re.search(
            r'(?:return|new|throw|else|case|instanceof|=|,)\s*$', before)

    @staticmethod
    def _looks_like_var_decl(masked, start, end):
        seg = masked[max(0, start - 160):start]
        idx = max(seg.rfind(';'), seg.rfind('{'), seg.rfind('}'))
        before = seg[idx + 1:].strip()
        if not before or not re.search(r'[\w$>\]]\s+$', before):
            return False
        if re.search(r'(?:return|new|throw|else|case|instanceof|=|\(|,)\s*$', before):
            return False
        after = masked[end:end + 10].lstrip()
        if not after or after[0] not in '=;,):':
            return False
        return True

    # ------------------------------------------------------------------- file
    def process_file(self, fp: Path):
        text = fp.read_text(errors='replace')
        masked = strip_comments_and_strings(text)
        anns = scan_annotations(text)
        mixin_ann = next((a for a in anns if a['name'] == 'Mixin'), None)
        if mixin_ann is None:
            return False
        imports = parse_imports(text)
        spans = []
        targets = []
        # ---- resolve @Mixin targets
        body_rng, args = None, mixin_ann['args']
        # value = Class[] expression
        val = args.get('value')
        if val is not None:
            v = val.strip()
            if v.startswith('{') and v.endswith('}'):
                v = v[1:-1]
            for part in split_top(v):
                part = part.strip()
                if not part or part.startswith('"'):
                    continue
                cls = resolve_class_ref(part, imports, self.index)
                if cls:
                    targets.append(cls)
                else:
                    self._unres(mixin_ann.get('file') or fp, text, mixin_ann['start'],
                                'mixin-target', part, [], f'cannot resolve @Mixin target {part!r}')
        # targets = "dotted.Name"
        targ = args.get('targets')
        if targ is not None:
            m_open = masked.find('(', mixin_ann['start'], mixin_ann['end'])
            if m_open != -1:
                m_body_start = m_open + 1
                _mb, m_amap = args_in_span_helper(text, m_open, mixin_ann['end'])
                if 'targets' in m_amap:
                    vs, ve = m_amap['targets']
                    val_text = text[m_body_start + vs:m_body_start + ve]
                    for ls, le, raw_inner in find_string_literals(val_text):
                        raw = unescape_java(raw_inner)
                        if not raw:
                            continue
                        gs = m_body_start + vs + ls
                        try:
                            new_raw, ch = self._fix_class_string(raw)
                            ti = self._class_string_to_internal(new_raw)
                            if ti:
                                targets.append(ti)
                                if ch and new_raw != raw:
                                    spans.append((gs, gs + (le - ls), join_dotted_java(new_raw)))
                            else:
                                self._unres(fp, text, gs, 'mixin-target', raw, [],
                                            f'@Mixin targets {raw!r} not in 26.3')
                        except Unresolved as e:
                            self._unres(fp, text, gs, 'mixin-target', raw, [], e.reason)

        if not targets:
            return False
        self.stats['files'] += 1

        all_ann_ranges = [(a['start'], a['end']) for a in anns]

        def ann_body(open_idx, ann_end):
            return text[open_idx + 1:ann_end - 1]

        def args_in_span(abs_open, abs_close_excl):
            # returns (body_start_abs, spans_dict)
            body = text[abs_open + 1:abs_close_excl - 1]
            return abs_open + 1, parse_body_args_spans(body)

        # annotation rewriting helper: rewrite string literals inside a specific arg
        def rewrite_arg_literals(open_abs, close_excl, arg_key, transform, kind, ann_name):
            body_start, amap = args_in_span(open_abs, close_excl)
            if arg_key not in amap:
                return 0
            vs, ve = amap[arg_key]
            val_text = text[body_start + vs:body_start + ve]
            n_fixed = 0
            for ls, le, raw_inner in find_string_literals(val_text):
                raw_val = unescape_java(raw_inner)
                if not raw_val:
                    continue
                try:
                    res = transform(raw_val)
                    if res is None:
                        continue
                    new_val, changed, note = res
                    if changed and new_val != raw_val:
                        gs = body_start + vs + ls
                        spans.append((gs, gs + (le - ls), join_dotted_java(new_val)))
                        n_fixed += 1
                        if note and 'desc' in note:
                            self.stats['desc_updates'] += 1
                except Unresolved as e:
                    gs = body_start + vs + ls
                    self._unres(fp, text, gs, kind, raw_val, targets, e.reason)
            return n_fixed

        # ---- iterate annotations
        for a in anns:
            name = a['name']
            if name in ('Mixin', 'Unique', 'Final', 'Mutable', 'Constant', 'Local',
                        'Share', 'Pseudo'):
                continue
            has_parens = '(' in masked[a['start']:a['end']]
            open_abs = masked.find('(', a['start'], a['end']) if has_parens else None
            close_excl = a['end']

            if name in MIXIN_INJECTORS and name != 'Overwrite':
                if has_parens:
                    n = rewrite_arg_literals(
                        open_abs, close_excl, 'method',
                        lambda v: self.fix_method_target(v, targets), 'method-target', name)
                    if n:
                        self.stats['method_targets'] += n
                # nested @At(...) blocks anywhere inside this annotation
                raw_body = text[a['start']:a['end']]
                sbody = strip_comments_and_strings(raw_body)
                for atm in re.finditer(r'@At\s*\(', sbody):
                    at_open_rel = atm.end() - 1
                    at_end_rel = find_balanced_paren(sbody, at_open_rel)
                    at_open_abs = a['start'] + at_open_rel
                    at_close_abs = a['start'] + at_end_rel
                    n = rewrite_arg_literals(
                        at_open_abs, at_close_abs, 'target',
                        lambda v: self.fix_anchor_target(v, targets), 'at-target', '@At')
                    if n:
                        self.stats['at_targets'] += n
                continue

            if name in ('Accessor', 'Invoker'):
                kind = 'f' if name == 'Accessor' else 'm'
                handled_explicit = False
                if has_parens:
                    body_start, amap = args_in_span(open_abs, close_excl)
                    if 'value' in amap:
                        vs, ve = amap['value']
                        for ls, le, raw_inner in find_string_literals(
                                text[body_start + vs:body_start + ve]):
                            raw_val = unescape_java(raw_inner)
                            if not raw_val:
                                continue
                            try:
                                new_val, changed, note = self.fix_member_name_string(
                                    raw_val, targets, kind)
                                if changed:
                                    gs = body_start + vs + ls
                                    spans.append((gs, gs + (le - ls), join_dotted_java(new_val)))
                                    self.stats['accessors'] += 1
                                handled_explicit = True
                            except Unresolved as e:
                                gs = body_start + vs + ls
                                self._unres(fp, text, gs, name.lower(), raw_val, targets, e.reason)
                        if handled_explicit:
                            continue
                # value-less @Accessor / @Invoker: derive from following method name
                dkind, mname, _ = extract_member_decl_after(text, a['end'])
                if dkind != 'method' or mname == '?':
                    continue
                prefixes = ('get', 'set', 'is') if name == 'Accessor' else ('call', 'invoke')
                derived = depluralize_remove_prefix(mname, prefixes) or mname
                # if the derived name already exists, leave alone
                chains = [self.full_chain(t) for t in targets]
                if any(self._hits(ch, derived, kind) for ch in chains):
                    continue
                try:
                    new_name, changed, note = self.fix_member_name_string(
                        derived, targets, kind)
                    if changed:
                        ins = f'("{new_name}")'
                        if not has_parens:
                            spans.append((a['end'], a['end'], ins))
                        else:
                            spans.append((open_abs + 1, open_abs + 1, f'"{new_name}"'))
                        self.stats['accessors'] += 1
                    else:
                        # derived name unchanged but did not exist? try handler method name
                        raise Unresolved(f'accessor member {derived!r} not found on target')
                except Unresolved as e:
                    self._unres(fp, text, a['start'], name.lower(), derived, targets, e.reason)
                continue

            if name in ('Shadow', 'Overwrite'):
                dkind, mname, mtype = extract_member_decl_after(text, a['end'])
                if dkind == 'unknown' or mname == '?':
                    continue
                kind = 'f' if dkind == 'field' else 'm'
                chains = [self.full_chain(t) for t in targets]
                if any(self._hits(ch, mname, kind) for ch in chains):
                    continue
                try:
                    new_name, _nd, changed, note = self.resolve_member(targets, mname, kind)
                except Unresolved as e:
                    self._unres(fp, text, a['start'], f'{name.lower()}-{dkind}', mname,
                                targets, e.reason)
                    continue
                if not changed:
                    continue
                # locate declaration name offset right after annotation
                tail_start = a['end']
                tail = text[tail_start:tail_start + 600]
                dm = re.search(r'(?<![\w$])' + re.escape(mname) + r'(?![\w$])', tail)
                if not dm:
                    self._unres(fp, text, a['start'], f'{name.lower()}-{dkind}', mname,
                                targets, 'could not locate member declaration')
                    continue
                decl_span = (tail_start + dm.start(), tail_start + dm.end())
                try:
                    mspans = self._collect_member_rename(
                        masked, mname, new_name, kind, decl_span, all_ann_ranges)
                except Unresolved as e:
                    self._unres(fp, text, a['start'], f'{name.lower()}-{dkind}', mname,
                                targets, e.reason)
                    continue
                spans.extend(mspans)
                self.stats['shadow_renames'] += 1
                self.changes.append({'file': str(fp), 'kind': f'{name.lower()}-{dkind}',
                                     'old': mname, 'new': new_name})

        if not spans:
            return False
        new_text = self._apply_spans(text, spans)
        if new_text == text:
            return False
        if not self.dry_run:
            fp.write_text(new_text)
        return True

    def _fix_class_string(self, raw):
        if '/' in raw:
            dotted = raw.replace('/', '.')
        else:
            dotted = raw
        if self._class_string_to_internal(raw):
            # already valid 26.3
            mapped = raw
            return raw, False
        res = self.remapper._map_import_fqn(dotted)
        if res:
            ti = self.to_internal(res)
            if ti:
                # Mixin targets strings use internal-with-dots + $ for inner
                new_raw = ti.replace('/', '.')
                return new_raw, new_raw != raw
        raise Unresolved(f'@Mixin targets {raw!r} not mapped')

    def _class_string_to_internal(self, s):
        cand = s.replace('.', '/')
        if cand in self.index:
            return cand
        # nested dotted class string a.b.Outer.Inner -> a/b/Outer$Inner
        parts = s.split('.')
        for cut in range(len(parts) - 1, 0, -1):
            c = '/'.join(parts[:cut]) + '$' + '$'.join(parts[cut:])
            if c in self.index:
                return c
        return None

    def run(self, src_root: Path):
        changed = 0
        for fp in sorted(src_root.rglob('*.java')):
            try:
                if self.process_file(fp):
                    changed += 1
            except Exception as e:  # noqa: BLE001
                self.unresolved.append({'file': str(fp), 'line': 0, 'kind': 'parser',
                                        'name': '', 'targets': [],
                                        'reason': f'{type(e).__name__}: {e}'})
        self.stats['unresolved'] = len(self.unresolved)
        return changed


def args_in_span_helper(text, open_abs, close_excl):
    body_start = open_abs + 1
    body = text[body_start:close_excl - 1]
    return body_start, parse_body_args_spans(body)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--index', default=str(DEFAULT_INDEX))
    ap.add_argument('--class-map', default=str(DEFAULT_CLASS_MAP))
    ap.add_argument('--member-map', default=str(DEFAULT_MEMBER_MAP))
    ap.add_argument('--ledger', default=str(DEFAULT_LEDGER))
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--json')
    ap.add_argument('--quiet', action='store_true')
    args = ap.parse_args()

    index = json.loads(Path(args.index).read_text())
    class_map_raw = json.loads(Path(args.class_map).read_text())
    class_map = load_class_map(args.class_map, args.ledger)
    member_map = json.loads(Path(args.member_map).read_text())
    ledger = json.loads(Path(args.ledger).read_text()) if args.ledger and Path(args.ledger).exists() else {}
    remapper = Remapper(index, class_map, member_map, dry_run=True,
                        ledger_classes=set(ledger.get('class_renames', {})))
    fixer = MixinFixer(index, class_map_raw, remapper, member_map, ledger, dry_run=args.dry_run)
    changed = fixer.run(Path(args.src))
    result = {'changed_files': changed, **fixer.stats, 'unresolved_items': fixer.unresolved,
              'changes': fixer.changes}
    print(f"mixinfix: files={changed} method_targets={fixer.stats['method_targets']} "
          f"at_targets={fixer.stats['at_targets']} accessors={fixer.stats['accessors']} "
          f"shadow_renames={fixer.stats['shadow_renames']} "
          f"desc_updates={fixer.stats['desc_updates']} unresolved={fixer.stats['unresolved']}")
    if not args.quiet:
        for u in fixer.unresolved[:20]:
            print(f"  UNRESOLVED {Path(u['file']).name}:{u['line']} [{u['kind']}] "
                  f"{u['name']}: {u['reason'][:140]}")
    if args.json:
        Path(args.json).write_text(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
