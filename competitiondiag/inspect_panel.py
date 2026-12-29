"""Audit by parsing the actual DATA, original N indices and independent token offsets."""
import sys,json,re,csv,hashlib
from pathlib import Path
H=Path(__file__).resolve().parent
R=H.parent
sys.path.insert(0,str(R/'basediag'))
import audit as v
from audit import need,read,lines,digest,stamp
A=R/'experiment_artifacts'
P=A/'memory_topic_recognition_01/free'
# first N, N to edit for target 0, N to edit for target 1
SPEC={4:(11,[11],[12]),7:(6,[8,9,10],[6,7]),12:(8,[10],[8,9]),14:(6,[6,7],[8]),
20:(4,[4],[6,7,8]),23:(16,[16],[18,19,20]),25:(10,[12,13,14],[10,11]),
33:(8,[10,11,12],[8,9]),35:(6,[8,9,10],[6,7]),42:(10,[10,11],[12]),
45:(12,[16,17,18],[12,13,14,15]),50:(6,[8,9,10],[6,7])}
def guards(s,q,u):
 if (s,q)==(4,11):return 'Good idea—',', so adding raspberries sounds easy.'
 if (s,q)==(7,6):return 'keep it pre-2019, ','. got anything that fits the hidden-powered male antihero thing?'
 if (s,q)==(7,7):return 'Got it—pre-2019',u[u.index('. Before I list options:'):]
 return '',''
def parse(b):
 x=b['content'];data=x.split('\nDATA\n')[1].split('\nTOPICS\n')[0]
 return x,data,v.parse(data)
def literal(t):
 return json.dumps(t,ensure_ascii=False)[1:-1].replace('<',r'\u003c').replace('>',r'\u003e')
def expand(pattern):
 words=['']
 for t in re.split(r'[{}]',pattern):words=[w+x for w in words for x in t.split('|')]
 return list(dict.fromkeys(words))
def scene_bank():
 return {l.split(' ',1)[0]:expand(l.split(' ',1)[1]) for l in (H/'scenes.txt').read_text().splitlines() if l and l[0].isdigit()}
def recover(edits,blind,pairs):
 origin={x['id']:x for x in lines(P/'panel/blind.jsonl')}
 kb=lines(P/'panel/key.jsonl');src=lines(A/'ab_maskfix_b13/infer/inputs.jsonl')
 index={b['id']:b for b in blind}
 need(len(blind)==len(index)==96 and len(pairs)==len(kb)==48,'SIZE')
 bank=scene_bank()
 need(set(edits)==set(bank) and len(edits)==51,'EDITS')
 for k,w in edits.items():
  need(set(w)=={'index','text','delta','matched'} and v.natural(w['index']) and w['index']<len(bank[k]) and bank[k][w['index']]==w['text'] and type(w['matched'])==list and len(w['matched'])==2 and all(type(u)==bool for u in w['matched']) and len(w['delta'])==2 and all(type(x)==int for x in w['delta']),'SCENE')
 ev={(int(x[0]),int(x[1])):set(map(int,x[2].split(','))) for x in list(csv.reader((R/'topicdiag/items.tsv').read_text().splitlines(),delimiter='\t'))[1:]}
 expected=[];changes={}
 for p,k in zip(pairs,kb,strict=True):
  i,s,j=k['id'],k['seq'],k['target'];a=SPEC[s][0];qs=SPEC[s][j+1]
  need(p==dict(id=i,seq=s,target=j,kind=k['kind'],neutral=p['neutral'],edits=[f'{s}/{q}' for q in qs]),'KEY')
  m=p['neutral']
  need(index.get(i)==origin[i] and m in index and i!=m,'ORIGINAL')
  need(set(index[m])=={'id','n','content'} and index[m]['n']==1 and m==hashlib.sha256((index[m]['content']+'\n1').encode()).hexdigest()[:24],'BIND')
  x,raw,d=parse(index[i]);y,fresh,e=parse(index[m])
  need(x.replace(raw,fresh,1)==y and raw!=fresh,'PROMPT')
  need(d['N']==src[s-1]['N'][a:a+len(d['N'])] and d['O']==src[s-1]['O'] and d['H']==d['D']==[],'SOURCE')
  need({**e,'N':d['N']}==d and len(d['N'])==len(e['N']),'CONTEXT')
  need(not ev[s,j].intersection(qs) and ev[s,1-j]<=set(qs),'EVIDENCE')
  expected.append([i,m] if (j==0)==(k['kind']=='front') else [m,i])
  changes[i]=[]
  for q,(old,new) in enumerate(zip(d['N'],e['N'],strict=True),a):
   if q not in qs:need(old==new,'PROTECTED');continue
   name=f'{s}/{q}'
   pre,post=guards(s,q,old[1]);w=edits[name]['text']
   need(old[1].startswith(pre) and old[1].endswith(post) and new==[old[0],pre+w+post],'PATCH')
   piece=literal(old[1][len(pre):len(old[1])-len(post)])
   need(x.count(piece)==1,'UNIQUE')
   changes[i].append((name,piece,literal(w)))
  for _,piece,w in changes[i]:x=x.replace(piece,w,1)
  need(x==y,'BYTE')
 need(sum(expected,[])==[b['id'] for b in blind],'ORDER')
 return changes
def fmt(tok,t):
 return tok.apply_chat_template([{'role':'user','content':t}],tokenize=False,add_generation_prompt=True,enable_thinking=False)
def scan(tok,head,word,tail):
 z=tok(head+word+tail,add_special_tokens=False,return_offsets_mapping=True)
 a=len(head);b=a+len(word);offset=z['offset_mapping'];ids=z['input_ids']
 active=[i for i,(x,y) in enumerate(offset) if y>a and x<b]
 need(active and active==list(range(active[0],active[-1]+1)),'OFFSETS')
 left=active[0];right=active[-1]+1
 before=[tuple(x) for x in offset[:left]]
 after=[(x-len(word),y-len(word)) for x,y in offset[right:]]
 return (len(ids),left,right,ids[:left],ids[right:],before,after),ids[left:right]

def select_independent(tok,ctx,old,pool):
 references=[scan(tok,l,old,r) for l,r in ctx]
 best=None
 for rank,text in enumerate(pool):
  ok=[];delta=[]
  for (l,r),(before,ids) in zip(ctx,references,strict=True):
   after,inside=scan(tok,l,text,r)
   ok.append(after==before and ids!=inside)
   delta.append(after[0]-before[0])
  by=(ok.count(False),max(abs(x) for x in delta),abs(delta[0])+abs(delta[1]),rank)
  if best is None or by<best[0]:best=(by,dict(index=rank,delta=delta,text=text,matched=ok))
  if by[0]==0:break
 return best[1]
def check_local(edits,blind,pairs,plan,tok):
 need(tok.is_fast,'FAST_TOKENIZER')
 changes=recover(edits,blind,pairs)
 index={b['id']:b['content'] for b in blind}
 v.validate_plan(plan,'TRI',{b['id']:(b,) for b in blind},tok)
 oldplan=read(P/'TRI/plan.json')
 need({**plan,'rows':oldplan['rows']}==oldplan,'CONFIG')
 cp={b['id']:b for b in plan['rows']}
 need([cp[c['id']] for c in oldplan['rows']]==oldplan['rows'],'ORIGINAL_PLAN')
 bank=scene_bank();contexts={};out=[];miss=[]
 for pair in pairs:
  i,m=pair['id'],pair['neutral'];a,b=cp[i],cp[m]
  left,right=[fmt(tok,index[k]) for k in (i,m)]
  need(a['headers']==b['headers'],'HEADER')
  spans=[]
  for name,raw,w in changes[i]:
   need(left.count(raw)==1,'SPAN')
   head,tail=left.split(raw)
   contexts.setdefault(name,[]).append((head,tail))
   spans.append((len(head),len(head)+len(raw),name))
  spans.sort()
  # Verify final token IDs and character-offset spans of every protected token.
  fixed=[];widths=[];ranges=[]
  for text,side in [(left,0),(right,1)]:
   off=tok(text,add_special_tokens=False,return_offsets_mapping=True)
   bounds=[];move=0
   for lo,hi,name in spans:
    width=len(edits[name]['text']) if side else hi-lo
    bounds.append((lo+move,lo+move+width))
    move+=width-(hi-lo)
   keep=[];counts=[]
   for q,(lo,hi) in enumerate(off['offset_mapping']):
    if all(hi<=u or lo>=v0 for u,v0 in bounds):
     delta=sum((v0-u)-(end-start) for (u,v0),(start,end,_) in zip(bounds,spans) if v0<=lo)
     keep.append([q,off['input_ids'][q],lo-delta,hi-delta])
   windows=[]
   for lo,hi in bounds:
    touched=[q for q,(a0,b0) in enumerate(off['offset_mapping']) if a0<hi and b0>lo]
    need(touched and touched==list(range(touched[0],touched[-1]+1)),'OFFSET_MAP')
    windows.append([touched[0],touched[-1]+1])
    counts.append(len(touched))
   ranges.append(windows)
   fixed.append(keep);widths.append(counts)
  exact=len(a['prefix'])==len(b['prefix']) and fixed[0]==fixed[1] and ranges[0]==ranges[1] and widths[0]==widths[1] and min(widths[0])>0
  if not exact:miss.append(i)
  out.append(dict(id=i,neutral=m,prefix=[len(a['prefix']),len(b['prefix'])],widths=widths,ranges=ranges,protected=list(map(stamp,fixed)),exact=exact))
 # Re-enumerate deterministically without the producer or isolated text lengths.
 for k,ctx in contexts.items():
  need(len(ctx)==2,'BOTH')
  raw=next(piece for items in changes.values() for key,piece,_ in items if key==k)
  need(edits[k]==select_independent(tok,ctx,raw,bank[k]),'NOT_FIRST')
 return dict(rows=out,position_misses=miss,length_misses=sorted(k for k in edits if any(edits[k]['delta'])),
             span_misses=sorted(k for k in edits if not all(edits[k]['matched'])))
