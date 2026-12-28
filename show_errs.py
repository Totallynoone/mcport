import json, sys
errs=json.load(open('reports/trinkets/iter2_errors.json'))
flt=sys.argv[1] if len(sys.argv)>1 else ''
for e in errs:
    if flt and flt not in e['file']: continue
    det=' ; '.join(e['det'])
    print(f"{e['file'].split('/')[-1]}:{e['line']}: {e['msg']} || {e['src']} || {det}")
