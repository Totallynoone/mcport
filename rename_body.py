import re, json
from pathlib import Path
ROOT = Path("/data/user/0/ai.antigem/files/home/projects/mcport")
SRC = ROOT/"work/trinkets/src/main/java"
with open(ROOT/"database/mappings/yarn_to_mojang_1.21.5.json") as f: y2m=json.load(f)
MANUAL = json.load(open(ROOT/"database/mappings/manual_renames.json")) if (ROOT/"database/mappings/manual_renames.json").exists() else {}
# Reconstruct RENAMES values from script text:
import importlib.util
spec = importlib.util.spec_from_file_location("ft", str(ROOT/"fix_trinkets.py"))
# avoid running main: parse via regex instead
src = (ROOT/"fix_trinkets.py").read_text()
m = re.search(r'MANUAL = \{(.*?)\n\}', src, re.S)
MANUAL = dict(re.findall(r'"([^"]+)":\s*"([^"]+)"', m.group(1)))
RENAMES = {**y2m, **MANUAL}
new_to_old = {}
for o,n in RENAMES.items():
    if o!=n: new_to_old.setdefault(n, []).append(o)

def short(x): return x.rsplit('.',1)[-1]

for fp in sorted(SRC.rglob("*.java")):
    lines = fp.read_text().split('\n')
    pairs = {}
    for l in lines:
        mm = re.match(r'\s*import\s+(static\s+)?([\w.]+);', l)
        if mm:
            fq = mm.group(2)
            if fq in new_to_old:
                for o in new_to_old[fq]:
                    if short(o)!=short(fq):
                        pairs.setdefault(short(o), short(fq))
    if not pairs: continue
    changed=False
    for i,l in enumerate(lines):
        if l.lstrip().startswith('import '): continue
        for old, new in pairs.items():
            newl = re.sub(r'(?<![\w$.])'+re.escape(old)+r'(?![\w])', new, l)
            if newl != l: l = newl; changed=True
        lines[i]=l
    if changed:
        fp.write_text('\n'.join(lines))
        print(fp.name, pairs)
