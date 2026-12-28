import re, sys
log = open(sys.argv[1], errors='ignore').read()
flt = sys.argv[2] if len(sys.argv)>2 else ''
lines = log.split('\n')
i=0; seen=set()
while i < len(lines):
    m = re.search(r'/trinkets/(src/\S+\.java):(\d+): error: (.*)$', lines[i])
    if m:
        f, ln, msg = m.group(1), int(m.group(2)), m.group(3)
        block = []
        j = i+1
        while j < len(lines) and j <= i+6 and lines[j].startswith('  '):
            block.append(lines[j].strip()); j += 1
        k=(f,ln,msg,tuple(block))
        if k not in seen and (flt in f):
            seen.add(k)
            print(f"{f.split('/')[-1]}:{ln}: {msg}")
            for b in block: print("    ", b)
    i += 1
