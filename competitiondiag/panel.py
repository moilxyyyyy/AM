"""No model imports. Compile a candidate panel on the CPU, never authorize a run."""
import sys,json,itertools,re,hashlib
from pathlib import Path
H=Path(__file__).resolve().parent
R=H.parent
sys.path.insert(0,str(R/'basediag'))
import audit as audit
from run_local import canvas
from audit import read,lines,need,digest,stamp
A=R/'experiment_artifacts'
P=A/'memory_topic_recognition_01/free'
D=A/'memory_boundary_01'
TIP='04e2f22675d1adb784c47ae6cfb630dd35f437d4'
# Original N indices, inclusive. Ranges correspond to queried target 0 and 1.
MAP={4:((11,11),(12,12)),7:((8,10),(6,7)),12:((10,10),(8,9)),14:((6,7),(8,8)),
20:((4,4),(6,8)),23:((16,16),(18,20)),25:((12,14),(10,11)),33:((10,12),(8,9)),
35:((8,10),(6,7)),42:((10,11),(12,12)),45:((16,18),(12,15)),50:((8,10),(6,7))}
PART={(4,11):'pomegranate juice is already kind of my go-to in the mornings',
 (7,6):'and if it helps narrow it down: i usually go for audiobooks with a single narrator (full-cast stuff throws me off)',
 (7,7):' and single-narrator audiobooks'}
def enc(x):return json.dumps(x,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def escaped(x):return enc(x)[1:-1].replace('<',r'\u003c').replace('>',r'\u003e')
def job(text):
 return dict(id=hashlib.sha256((text+'\n1').encode()).hexdigest()[:24],content=text,n=1)
def bank():
 f=H/'scenes.txt'
 need(digest(f)=='08262ca54538a32aab8712152ec6b491ecbeecd4b2d6cb99400d59d3c4373a25','BANK')
 out={}
 for line in f.read_text().splitlines():
  if not line or line.startswith('#'):continue
  key,pattern=line.split(' ',1)
  units=[part[1:-1].split('|') if part.startswith('{') else [part] for part in re.split(r'(\{[^{}]+\})',pattern)]
  words=list(dict.fromkeys(''.join(v) for v in itertools.product(*units)))
  need(key not in out and all(w.strip() and not re.search(r'[{}|\n<>"]|  ',w) for w in words),'SYNTAX')
  out[key]=words
 need(set(out)=={f'{s}/{q}' for s,ranges in MAP.items() for a,b in ranges for q in range(a,b+1)},'COVER')
 return out
def parents():
 for f,h in [(P/'panel/blind.jsonl','6683575342825f8a8afeca830c76caf7e8273612701fa9647e49691e5c5f51f9'),
 (P/'panel/key.jsonl','f5020c11f5c5ffbac74f98fb2864f4145b5de845daf5f16b1e00143f22bd0f0e'),
 (R/'topicdiag/items.tsv','d3a199abbbc1cafd809fe344af5e6a0e45f366084c8e3a55a0a94a3baa543a90'),
 (D/'MANIFEST.sha256','62003548d74eadbc6e73e695c8809bb1fd033de4ae4a741d8e80599f19df644b')]:
  need(digest(f)==h,'LOCK')
 for row in (D/'MANIFEST.sha256').read_text().splitlines():need(digest(D/row[66:])==row[:64],'PARENT')
 raw=lines(A/'ab_maskfix_b13/infer/inputs.jsonl')
 blind={x['id']:x for x in lines(P/'panel/blind.jsonl')}
 base=read(D/'plan.json')
 need(base==read(P/'TRI/plan.json') and base['special']==[0,1,2,6],'PLAN')
 ref={x['id']:x for x in base['rows']}
 keys=lines(P/'panel/key.jsonl')
 need(len(keys)==len(blind)==len(ref)==48,'N')
 groups={}
 for k in keys:
  s,j,i=k['seq'],k['target'],k['id']
  text=blind[i]['content']
  need(job(text)==blind[i],'ID')
  a,b=MAP[s][j]
  spans={}
  for q in range(a,b+1):
   v=raw[s-1]['N'][q][1]
   old=PART.get((s,q),v)
   need(old in v and text.count(escaped(old))==1,'UNIQUE')
   spans[f'{s}/{q}']=escaped(old)
  groups.setdefault((s,j),[]).append((k,blind[i],ref[i],spans))
 need(list(groups)==[(s,j) for s in MAP for j in (0,1)] and all([z[0]['kind'] for z in v]==['front','near'] and v[0][3]==v[1][3] for v in groups.values()),'PAIR')
 return groups
def render(tok,text):
 return tok.apply_chat_template([dict(role='user',content=text)],tokenize=False,enable_thinking=False,add_generation_prompt=True)
def choose(pool,contexts,ids):
 # Accept only a common, individually exact edit in both complete rendered prompts.
 best=None
 for n,w in enumerate(pool):
  changes=[len(ids(left+w+right))-orig for left,right,orig in contexts]
  rank=(max(map(abs,changes)),sum(map(abs,changes)),n)
  if best is None or rank<best[0]:best=(rank,dict(index=n,text=w,delta=changes))
  if not rank[0]:break
 return best[1]
def assemble(groups,selected):
 blind=[];pairs=[]
 for g,(key,two) in enumerate(groups.items()):
  for k,b,ref,spans in two:
   text=b['content']
   for name,old in spans.items():
    text=text.replace(old,selected[name]['text'],1)
   m=job(text)
   pairs.append(dict(id=b['id'],neutral=m['id'],seq=k['seq'],target=k['target'],kind=k['kind'],edits=list(spans)))
   blind.extend([b,m] if (k['target']+(k['kind']=='near'))%2==0 else [m,b])
 need(len(set(x['id'] for x in blind))==96,'DUPLICATE')
 return blind,pairs
def build(tok):
 groups=parents();bk=bank();edits={}
 ids=lambda t:tok.encode(t,add_special_tokens=False)
 for two in groups.values():
  for k,b,c,_ in two:need(canvas(tok,b,False)==c,'CONTROL')
  for name,old in two[0][3].items():
   ctx=[]
   for _,b,_,_ in two:
    full=render(tok,b['content'])
    need(full.count(old)==1,'RENDER_SPAN')
    left,right=full.split(old)
    ctx.append((left,right,len(ids(full))))
   edits[name]=choose(bk[name],ctx,ids)
 blind,pairs=assemble(groups,edits)
 plan=dict(arm='TRI',eos=tok.eos_token_id,special=sorted(set(tok.all_special_ids)),rows=[canvas(tok,b,False) for b in blind])
 return edits,blind,pairs,plan
