import zipfile, re, json, collections, sys
ROOT='/data/user/0/ai.antigem/files/home/projects/mcport'
# 1. Intermediary
z=zipfile.ZipFile(f'{ROOT}/database/mappings/intermediary.jar')
lines=z.read('mappings/mappings.tiny').decode().split('\n')
off2int={}; int2off={}; int_members={}
cur_off=cur_int=None
for l in lines[1:]:
    if l.startswith('c\t'):
        _,cur_off,cur_int=l.split('\t'); off2int[cur_off]=cur_int; int2off[cur_int]=cur_off
    elif l.startswith('\t') and not l.startswith('\t\t'):
        p=l.split('\t')
        if p[1] in ('m','f'):
            int_members[(cur_int,p[4])]=(cur_off,p[3],p[1],p[2])
# 2. Yarn
z=zipfile.ZipFile(f'{ROOT}/database/mappings/yarn.jar')
lines=z.read('mappings/mappings.tiny').decode().split('\n')
int2yarn={}; yarn_members={}
cur_int=None
for l in lines[1:]:
    if l.startswith('c\t'):
        _,cur_int,cy=l.split('\t'); int2yarn[cur_int]=cy
    elif l.startswith('\t') and not l.startswith('\t\t'):
        p=l.split('\t')
        if p[1] in ('m','f'):
            yarn_members[(cur_int,p[3])]=p[4]
# 3. Mojmap
prim={'void':'V','boolean':'Z','byte':'B','short':'S','int':'I','long':'J','char':'C','float':'F','double':'D'}
moj2off={}; rows=[]
cur_moj=cur_off=None
cls_re=re.compile(r'^(\S+) -> (\S+):$')
with open(f'{ROOT}/database/mappings/mojmap_1.21.5.txt') as f:
    for l in f:
        if not l.strip() or l.startswith('#'): continue
        if not l.startswith(' '):
            m=cls_re.match(l.strip())
            if m: cur_moj,cur_off=m.group(1),m.group(2); moj2off[cur_moj]=cur_off
            continue
        if ' -> ' not in l: continue
        left,obf=l.strip().rsplit(' -> ',1)
        left=re.sub(r'^\d+:\d+:', '', left)
        rows.append((cur_off,left,obf))
# pre-pass: moj2off complete before converting
def strip_generics(s):
    s=s.replace('<init>','\x01INIT\x01').replace('<clinit>','\x01CLINIT\x01')
    out=[]; depth=0
    for ch in s:
        if ch=='<': depth+=1
        elif ch=='>': depth-=1
        elif depth==0: out.append(ch)
    return ''.join(out).replace('\x01INIT\x01','<init>').replace('\x01CLINIT\x01','<clinit>')
def type_desc(t):
    t=t.strip()
    if t.endswith('[]'):
        r=type_desc(t[:-2])
        return None if r is None else '['+r
    if t in prim: return prim[t]
    o=moj2off.get(t)
    if o is None:
        # maybe inner class notation with dots converted? try replace last . with $
        if '.' in t:
            a,b=t.rsplit('.',1)
            o=moj2off.get(a+'$'+b)
        if o is None:
            if t.startswith('net.minecraft.'):
                return None
            return 'L'+t.replace('.','/')+';'
    return 'L'+o+';'
# fix moj2off keys: mojmap uses dot class names with $ inner already
moj_members={}
bad=0
for off_owner,left,obf in rows:
    left=strip_generics(left)
    is_method='(' in left
    if is_method:
        m=re.match(r'^(.*?)\s+([^\s(]+)\((.*)\)$', left)
        if not m:
            bad+=1; continue
        ret,name,args=m.group(1).strip(),m.group(2),m.group(3).strip()
        rd=type_desc(ret)
        argl=[]
        if args:
            for a in [x.strip() for x in args.split(',') if x.strip()]:
                d=type_desc(a)
                argl.append(d if d else '?')
        if rd is None or '?' in argl:
            bad+=1; continue
        desc='('+''.join(argl)+')'+rd
        kind='m'
    else:
        m=re.match(r'^(.*?)\s+([^\s]+)$', left)
        if not m: bad+=1; continue
        ft,name=m.group(1).strip(),m.group(2)
        d=type_desc(ft)
        if d is None: bad+=1; continue
        desc=d; kind='f'
    moj_members[(off_owner,obf,kind,desc)]=name
print('moj rows',len(rows),'parsed',len(moj_members),'bad',bad, file=sys.stderr)
# 4. Join -> variants: yarn_name -> [[moj_name, kind, arity], ...]
out = collections.defaultdict(lambda: collections.defaultdict(dict))
conflicts = 0
def desc_arity(desc):
    if not desc.startswith('('):
        return None
    inner = desc[1:desc.find(')')]
    n = 0; i = 0
    while i < len(inner):
        c = inner[i]
        if c == '[':
            i += 1; continue
        if c == 'L':
            j = inner.find(';', i)
            if j == -1: break
            i = j + 1; n += 1; continue
        i += 1; n += 1
    return n
for (int_owner, int_member), yarn_name in yarn_members.items():
    im = int_members.get((int_owner, int_member))
    if not im: continue
    off_owner, off_member, kind, desc = im
    moj = moj_members.get((off_owner, off_member, kind, desc))
    if moj is None: continue
    yc = int2yarn.get(int_owner)
    if not yc: continue
    ar = desc_arity(desc) if kind == 'm' else None
    key = (moj, kind, ar)
    d = out[yc][yarn_name]
    if key in d:
        continue
    # keep distinct variants; detect name collisions with different target names
    if d and all(v[0] != moj for v in d.values()):
        conflicts += 1
    d[key] = [moj, kind, ar]
result = {}
for yc, members in out.items():
    result[yc] = {}
    for yn, variants in members.items():
        result[yc][yn] = [variants[k] for k in sorted(variants, key=lambda x: (x[0], x[2] if x[2] is not None else -1))]
print('yarn classes with members:', len(result), 'conflicts:', conflicts, file=sys.stderr)
json.dump(result, open(f'{ROOT}/database/mappings/yarn_to_mojang_members_1.21.5.json','w'))
# spot checks
def show(c, m):
    v = result.get(c, {}).get(m)
    print(c.split('/')[-1], m, '->', v)
for c, m in [('net/minecraft/entity/Entity','getWorld'),('net/minecraft/entity/player/PlayerEntity','getStackInHand'),
             ('net/minecraft/entity/LivingEntity','getWorld'),('net/minecraft/item/ItemStack','isIn'),
             ('net/minecraft/screen/slot/Slot','getStack'),('net/minecraft/item/ItemStack','getItem'),
             ('net/minecraft/world/World','isClient'),('net/minecraft/text/MutableText','formatted'),
             ('net/minecraft/util/Identifier','of'),('net/minecraft/nbt/StringTag','of')]:
    show(c, m)
