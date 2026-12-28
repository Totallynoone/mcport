import re, sys, collections
log = open(sys.argv[1], errors='ignore').read()
lines = log.split('\n')
errs = []
i=0
while i < len(lines):
    m = re.search(r'/trinkets/(src/\S+\.java):(\d+): error: (.*)$', lines[i])
    if m:
        f, ln, msg = m.group(1), int(m.group(2)), m.group(3)
        extra = []
        j = i+1
        while j < len(lines) and j <= i+4 and lines[j].startswith('  '):
            extra.append(lines[j].strip()); j += 1
        errs.append((f, ln, msg, ' | '.join(extra)))
    i += 1
seen=set(); uniq=[]
for e in errs:
    k=(e[0], e[1], e[2], e[3])
    if k not in seen: seen.add(k); uniq.append(e)
print(f"RAW={len(errs)} UNIQUE={len(uniq)}")
byfile = collections.Counter(e[0] for e in uniq)
print("== ERRORS PER FILE ==")
for f,c in byfile.most_common(): print(f"{c:3} {f}")
# group message families
fam = collections.Counter()
for f,ln,msg,extra in uniq:
    fam[msg] += 1
print("== MESSAGE FAMILIES ==")
for m,c in fam.most_common(60): print(f"{c:3} {m}")
