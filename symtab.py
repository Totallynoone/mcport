import re, sys, collections
log = open(sys.argv[1], errors='ignore').read()
lines = log.split('\n')
errs = []
i=0
while i < len(lines):
    m = re.search(r'/trinkets/(src/\S+\.java):(\d+): error: (.*)$', lines[i])
    if m:
        f, ln, msg = m.group(1), int(m.group(2)), m.group(3)
        block = []
        j = i+1
        while j < len(lines) and j <= i+6 and lines[j].startswith('  '):
            block.append(lines[j].strip()); j += 1
        errs.append((f, ln, msg, block))
    i += 1
seen=set(); uniq=[]
for e in errs:
    k=(e[0], e[1], e[2], tuple(e[3]))
    if k not in seen: seen.add(k); uniq.append(e)
# symbol grouping
syms=collections.Counter()
for f,ln,msg,block in uniq:
    if msg=='cannot find symbol':
        sym='?'
        for b in block:
            if b.startswith('symbol:'): sym=b[len('symbol:'):].strip()
        syms[sym]+=1
print(f"UNIQUE={len(uniq)} CANNOT_FIND_SYMBOL_SYMS={len(syms)}")
for s,c in syms.most_common(): print(f"{c:3} {s}")
