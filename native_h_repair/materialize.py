"""CPU only. Rebuild targets without publishing conversations or retained private fields."""
from pathlib import Path
from hashlib import sha256
import csv,io,json,os,re,sys
D=Path(__file__).resolve().parent
R=D.parent
A=R/'gmem_research/audits/native_h_targets_01'
def require(ok,tag):
    if not ok: raise ValueError(tag)
def sha(b):return sha256(b).hexdigest()
def wire(obj):return json.dumps(obj,ensure_ascii=False,separators=(',',':'),sort_keys=True,allow_nan=False)
def dig(obj):return sha(wire(obj).encode())
def read(p,h):
    raw=p.read_bytes()
    require(sha(raw)==h,'PIN '+p.name)
    return raw.decode().splitlines()
def load():
    pins=json.loads('\n'.join(read(R/'native_h0/inputs.json','df14a35362db0ad72261ff08adac2ce4e5f164111b7d160da9c99c622967593b')))
    def rows(k):
        path,h=pins[k]
        return [json.loads(l) for l in read(R/path,h)]
    f=rows('fit')
    full=[t for t in rows('train') if t['mode']=='FULL']
    eligible=[q for q in rows('q') if q['placement']=='fit' and q['I_common']==q['F_common']==1 and q['keep']]
    ledger=list(csv.DictReader(read(A/'fit.csv','2444dc791d1c6a8998ce184ee4248dc7f0df01d73ce66b65609fa6f2372708f1')))
    return f,full,eligible,ledger,(D/'edits.txt').read_text(encoding='utf8').splitlines()
def norm(t):
    require(type(t)==list and len(t)==3 and all(type(s)==str and s.strip() for s in t[:2]) and
            (t[2] is None or type(t[2])==str and t[2].strip()),'TRIPLE')
    return tuple(' '.join((t[j] or '').casefold().split()) for j in (1,0,2))
def ids(s):return {int(x,16) for x in s if x!='-'}
def hx(j):return format(j,'X')
def repair(i,f,t,q,a,line):
    o=f['old_items']
    require(f['group_key']==t['group_key']==q['group_key'] and f['task']==t['task']=='T2' and
            t['mode']=='FULL' and t['schema']=='value_label_time_scope' and t['view_id']=='H','JOIN')
    require(str(i)==a['i'] and a['uid']==f['uid'] and dig(f)==a['source'],'SOURCE')
    require(dig(dict(O=o,spans=[{k:z[k] for k in ('ref','role','begin','end','text')} for z in f['old_dialogue']+f['new_dialogue']],kind='H'))==q['view_hash']==t['view_hash'],'VIEW')
    n=[z['ref'] for z in f['new_dialogue'] if z['role']=='user']
    require(','.join(n[-2:])==a['refs'],'REFS')
    y=t['target']
    pre=[x for j,x in enumerate(o) if j not in t['plan']['drop']]
    g=y[len(pre):]
    require(dig(y)==a['target'] and y[:len(pre)]==pre and t['plan']==dict(drop=sorted(ids(a['drop'])),n=len(g)),'ORIGINAL')
    h,*mods=line.split('|')
    num,codes,*u,why=h.split()
    require(num==str(i) and why and re.fullmatch('[cxm0-9]+|-',codes) and len(codes.strip('-'))==len(g),'ROW')
    r,k,und=map(ids,(a['r'],a['k'],a['u']))
    require(r|k|und==set(range(len(o))) and len(r)+len(k)+len(und)==len(o),'PARTITION')
    require(all(re.fullmatch(r'[+-][0-9A-F]+',x) for x in u) and len({x[0] for x in u})==len(u),'U_FORMAT')
    signs={x[0]:ids(x[1:]) for x in u}
    yes,no=signs.get('+',set()),signs.get('-',set())
    require(yes|no==und and not yes&no and sum(len(x)-1 for x in u)==len(und),'U_DECISION')
    drop=sorted(r|no)
    out={}; evidence=[]; actions=''
    scope={'l':'long_term','n':'current','s':'short_term','p':'past','u':None}
    for j,tr in enumerate(g):
        c=codes[j]
        if c in 'xm':
            require(c!='m' or a['e']!='-','MERGE')
            evidence.append(c)
            continue
        if c.isdigit():require(int(c)<len(n),'ANCHOR')
        evidence.append('/'.join(v[2:].lstrip('0') or '0' for v in (n[-3:] if c=='c' else [n[int(c)]])))
        out['G'+str(j)]=tr[:2]+[None if tr[2]=='unknown' else tr[2]]
    seen=set()
    for m in mods:
        if m.startswith('~ '):
            require(i==234 and m=='~ 6789ABCD' and '~' not in seen,'REBIND')
            seen.add('~')
            for b in m[2:]:
                j=int(b,16)
                require(j in r and o[j][0].startswith('Wife '),'ROLE')
                out['B'+b]=['Partner'+o[j][0][4:],*o[j][1:]]
            continue
        b,sc,s=m.split(' ',2)
        require(sc in scope and b not in seen and (b=='+' or 'G'+b in out),'PATCH')
        seen.add(b)
        name='Z' if b=='+' else 'G'+b
        v,label,_=out.get(name,[None]*3)
        body,sep,tag=s.partition('@')
        out[name]=[v if body=='=' else body,tag if sep else label,scope[sc]]
    require(('~' in seen)==(i==234) and ('+' in seen)==(i in {132,159,179,185,230,239,255}),'EXTRAS')
    if r:
        require(a['g']=='-' and i in (132,185) or a['g']!='-' and codes[int(a['g'][-1])]=='c','CORE')
        if a['g'].startswith('p'):require(a['g'][-1] in seen,'PARTIAL')
    for j in range(len(g)):
        name='G'+str(j)
        actions+=codes[j].upper() if name not in out else ('W' if out[name]!=g[j] else 'A')
    labels=sorted(out,key=lambda z:norm(out[z]))
    keeps=[j for j in range(len(o)) if j not in drop]
    add=[out[z] for z in labels]
    result=[o[j] for j in keeps]+add
    check(o,result,drop,len(add))
    row={b:t[b] for b in ('uid','group_key','task','view_id','view_hash','mode','schema','S_assumed','S_cert')}
    row.update(source=a['source'],original=a['target'],target=result,plan=dict(drop=drop,n=len(add)))
    old=''.join('K' if j in k else 'R' if j in r else '+' if j in yes else '-' for j in range(len(o)))
    record=[i,old,actions or '-',','.join(evidence),'.'.join(['O'+hx(j) for j in keeps]+labels),dig(result)]
    return row,record
def check(o,y,drop,n):
    require(type(n)==int and 0<=n<=len(y) and all(type(j)==int for j in drop),'PLAN')
    pre=[x for j,x in enumerate(o) if j not in drop]
    require(drop==sorted(set(drop)&set(range(len(o)))) and len(pre)+n==len(y),'PLAN')
    require(pre==y[:len(pre)],'KEEP')
    tail=y[len(pre):]
    keys=list(map(norm,tail))
    require(keys==sorted(keys),'ORDER')
    require(len(set(keys))==n,'DUP')
    require(not {norm(x)[1] for x in o}&{k[1] for k in keys},'REENTRY')
    require(all(k[2] not in ('unknown','unkown','short_tern') and k[0]!='null' for k in keys),'META')
def build(f,t,q,ledger,lines):
    a,b=({x['uid']:x for x in z} for z in (t,q))
    require(all(len(z)==309 for z in (a,b,t,q,ledger,f,lines,{x['group_key'] for x in f},{x['uid'] for x in f}))
            and set(a)==set(b)=={x['uid'] for x in f},'POOL')
    buf=io.StringIO()
    w=csv.writer(buf,lineterminator='\n')
    w.writerow(['i','O','G','N_indices_or_disposition','target_refs','target_sha256'])
    data=[]
    for i,x in enumerate(f,1):
        uid=x['uid']
        try:r,record=repair(i,x,a[uid],b[uid],ledger[i-1],lines[i-1])
        except ValueError as e:raise ValueError(f'{i} {e}') from e
        data.append(r)
        w.writerow(record)
    return data,buf.getvalue().encode()
def blob(data):return ''.join(wire(r)+'\n' for r in data).encode()
if __name__=='__main__':
    data,table=build(*load())
    if sys.argv[1:]==['--table']:
        sys.stdout.buffer.write(table)
    else:
        require(table==(D/'targets.csv').read_bytes(),'LEDGER')
        payload=blob(data)
        require(sha(payload)==(D/'full.sha256').read_text().strip(),'FULL')
        if len(sys.argv)>1:
            require(len(sys.argv)==3 and sys.argv[1]=='--private','ARGS')
            with os.fdopen(os.open(sys.argv[2],os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as f:f.write(payload)
        print('FULL',len(data),sha(payload))
