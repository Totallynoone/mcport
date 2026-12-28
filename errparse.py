#!/usr/bin/env python3
import re, sys, json, collections
log = open(sys.argv[1], errors='ignore').read().split('\n')
errs=[]
i=0
pat=re.compile(r'^(/data/\S+\.java):(\d+): error: (.*)$')
while i < len(log):
    m=pat.match(log[i])
    if not m:
        i+=1; continue
    f, ln, msg = m.group(1), int(m.group(2)), m.group(3)
    # echo line
    src = log[i+1] if i+1<len(log) and not log[i+1].startswith('/data/') else ''
    det=[]
    j=i+2
    while j<len(log) and log[j].startswith('  ') and not pat.match(log[j]):
        det.append(log[j].strip()); j+=1
    errs.append({'file':f.split('/trinkets/src/main/java/')[-1],'line':ln,'msg':msg,'src':src.strip(),'det':det})
    i=j
json.dump(errs, open(sys.argv[2],'w'), indent=1)
print("TOTAL", len(errs))
per=collections.Counter(e['file'] for e in errs)
print("== PER FILE ==")
for f,c in per.most_common(): print(f"{c:3} {f}")
