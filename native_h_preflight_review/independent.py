"""Second calculation from public inputs. Stdlib only. No tokenizer, model or project imports."""
import csv,hashlib,json,math,random,statistics,sys
from pathlib import Path
from collections import Counter
from itertools import accumulate

D=Path(__file__).resolve().parent
R=D.parent
A=R/'experiment_artifacts'
T=R/'native_h_preflight'
P=A/'native_h_preflight'
B=R/'native_h0b'
PINS={'experiment_artifacts/native_h1/run.json': '2d0c4c4f290c2121f66f8edd5a574378e4a0000adf13e03c83aa47fba0781579', 'native_h1/field_run.py': 'b5601867f2da1003bdb6bfd30d0d67be0103f73d8d1f75652bca8c11d9da33e0', 'native_h1/TASK.md': 'c6bd15483474863c4518e2dc336d2ff15b236f6d98d005c8a944226745e98ba3'}
def require(ok,key):
    if not ok:raise ValueError(key)
def sha(b):return hashlib.sha256(b).hexdigest()
def encode(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def jlines(f):return list(map(json.loads,f.read_bytes().splitlines()))
def csvrows(f):return list(csv.DictReader(f.read_text().splitlines()))
def check(f,h):require(sha(f.read_bytes())==h,f.name)
def span(x):return [min(x),float(statistics.median(x)),max(x)]
def bind():
    check(T/'TASK.md','5f8ffe97908f50de84be764361620c9a9799243106843a9be5bd3e497f1085ba')
    check(T/'sources.json','9cbb5310dc1242ed0ced710f1d8f1e30530101eea41c484cb1cf2218cab40706')
    for name,key in json.loads((T/'sources.json').read_bytes()).items():check(R/name,key)
    for f,h in [(T/'CODE.sha256','a284b1eaaeaf48ec2505ef300aeb12fe8f1883518d788134bf37cc572d8ed14b'),
                (P/'MANIFEST.sha256','ad4d4b2c326da1611691693c1713510f61d6ad99d8fc5018680ce6fff658e51a')]:
        check(f,h)
        names=set()
        for line in f.read_text().splitlines():
            key,name=line.split('  ')
            check(f.parent/name,key)
            names.add(name)
        if f.parent==P:require(len(names)==11 and names|{f.name}=={a.name for a in P.iterdir()},'files')
    for n,h in PINS.items():check(R/n,h)
    meta=json.loads((P/'runtime.json').read_bytes())
    require(meta['ref']==meta['doc']=='a9dabd078fa666bbc56b40b3e37ba01a745e50c5' and
        meta['forwards']==meta['dev']==0 and meta['fit_pairs']==309 and meta['task']==sha((T/'TASK.md').read_bytes()),'runtime')
    old=[v for v in jlines(A/'native_h0/lengths.jsonl') if v['part']=='fit']
    new=[]
    for j in range(3):
        part=jlines(P/f'lengths{j}.jsonl')
        require(len(part)==103,'shard')
        new.extend(part)
    fit=jlines(A/'ab_maskfix_b13/freeze/fit_inputs.jsonl')
    q={v['uid']:v for v in jlines(A/'ab_maskfix_12/source/qualification.jsonl')
       if v['placement']=='fit' and v['I_common']==v['F_common']==1}
    case=csvrows(R/'native_h_repair/cases.csv')
    votes=csvrows(R/'gmem_research/audits/native_h_targets_01/fit.csv')
    revisions=csvrows(R/'native_h_repair/targets.csv')
    require(len(fit)==len(q)==len({v['group_key'] for v in fit})==len({v['uid'] for v in fit})==309,'pool')
    same=set()
    for i,(f,a,b,c,t,z) in enumerate(zip(fit,old,new,case,votes,revisions,strict=True),1):
        uid=f['uid']
        require(uid==a['uid']==b['uid']==t['uid'] and str(i)==c['i']==t['i']==z['i'] and
             sha(encode(f))==t['source'] and q[uid]['group_key']==f['group_key'],'source')
        require(b['part']=='fit' and b['prefix']==a['prefix'] and a['p']==b['p']==int(c['p']) and a['y']==int(c['y0']),'prompt')
        for r in (a,b):
            require(all(r[k] is True for k in ('inline','fits','template_exact','template_text')),'flags')
            require(0<r['p']<=min(8192,q[uid]['L_max_illada'])-640 and 1<=r['y']<640,'capacity')
        control=z['target_sha256']==t['target']
        require(control==(c['same']=='1')==(a==b)==(a['target']==b['target'])==(a['seq']==b['seq']),'target')
        if control:same.add(i)
    require(len(same)==36,'controls')
    return old,new,same

def assign(length):
    # Pick a cut after the preceding record iff the halfway point to the next
    # cumulative length reaches the ideal boundary. Use exact integer arithmetic.
    n=(sum(length)-1)//65536+1
    end=sum(length)
    result=[]
    current=1
    left=0
    for k,size in enumerate(length):
        if current<n and n*(2*left+size)>=2*current*end:
            current+=1
        result.append(current)
        left+=size
    require(set(result)==set(range(1,n+1)),'cuts')
    return result

def random_bits(gen,q,n):
    return bytes(1 if gen.random()<q else 0 for _ in range(n))
def data(path):
    return [{k:(tuple(map(int,v.split())) if k=='lines' else int(v)) for k,v in r.items()} for r in csvrows(path)]
def portions(pairs):
    v=[math.fsum(column) for column in zip(*pairs)]
    return [round(1e6*r/sum(v)) for r in v],v
def replay(old,new,same):
    out={}
    diff=[]
    field=jlines(A/'native_h1/steps.jsonl')
    training=json.loads((A/'native_h1/run.json').read_bytes())
    require(len(field)==228 and training['train_count']==3708 and training['adapter']==field[-1]['checkpoint']
            and training['task']==sha((R/'native_h1/TASK.md').read_bytes()),'actual')
    for t,r in enumerate(field,1):
        rate=round(5e-5*(t/12 if t<=12 else (1+math.cos(math.pi*(t-12)/217))/2),15)
        require(r['t']==t and r['rate']==rate.hex(),'lr')
    lanes=('old','dynamic','fixed','paired')
    trace={k:[] for k in lanes}
    per={k:[Counter() for i in old] for k in lanes}
    monitor={k:Counter() for k in lanes}
    bystep={k:[] for k in lanes}
    ratios={k:[] for k in lanes}
    moved={k:set() for k in lanes}
    moments={k:[] for k in lanes}
    norm={k:[] for k in lanes}
    details={k:[Counter() for i in old] for k in lanes}
    for e in range(12):
        order=list(range(1,310))
        random.Random(42+e).shuffle(order)
        prev=random.Random(2000042+e)
        fresh=random.Random(2000042+e)
        more=random.Random(3000042+e)
        sizes=lambda rows:[rows[j-1]['p']+rows[j-1]['y']+1 for j in order]
        L0,L1=sizes(old),sizes(new)
        a,b=assign(L0),assign(L1)
        require(max(a)==max(b)==19,'step count')
        buckets={k:[[] for _ in range(19)] for k in lanes}
        for i,x,y,s,t in zip(order,L0,L1,a,b):
            p=old[i-1]['p']
            q=.001+.999*prev.random()
            m=random_bits(prev,q,x)
            r=.001+.999*fresh.random()
            v=random_bits(fresh,r,y)
            paired=m[:min(x,y)-1]+random_bits(more,q,max(0,y-x))+bytes([m[-1]])
            if s!=t:diff.append([e+1,i,s,t])
            for k,l,prob,bits in [('old',s,q,m),('dynamic',t,r,v),('fixed',s,r,v),('paired',s,q,paired)]:
                j=i-1
                track=monitor[k]
                track['moved']+=int(l!=s)
                if l!=s:moved[k].add(i)
                track['q_equal']+=int(q==prob)
                track['prompt_equal']+=int(m[:p]==bits[:p])
                track['eos_flip']+=int(m[-1]!=bits[-1])
                common=min(x,len(bits))-1
                track['common_answer_mask_equal']+=int(m[p:common]==bits[p:common])
                diag=details[k][j]
                diag['same_draws']+=int(m==bits and q==prob)
                delta=int.from_bytes(m[:p],'big')^int.from_bytes(bits[:p],'big')
                diag['prompt_flips']+=delta.bit_count()
                diag['body_flips']+=(int.from_bytes(m[p:common],'big')^int.from_bytes(bits[p:common],'big')).bit_count()
                diag['eos_flips']+=int(m[-1]!=bits[-1])
                diag['common_body']+=common-p
                diag['extension_mask']+=sum(bits[x-1:-1])
                diag['removed_mask']+=sum(m[len(bits)-1:-1])
                trig=(sum(bits[:p]),sum(bits[p:-1]),bits[-1])
                u,w,z=trig
                vals=Counter(dict(prompt=u,answer=w,eos=z,signal=int(w>0),both=int(w*z>0),
                            exposures=1,empty=int(not sum(trig)),all_answer=int(w==len(bits)-p-1)))
                per[k][j].update(vals)
                record=[e+1,l,i,prob.hex(),sha(bits)]
                trace[k].append(record)
                buckets[k][l-1].append((i,len(bits),vals,tuple(d/prob for d in trig),record,field[e*19+s-1]['tokens']))
        for k in lanes:
            for st,items in enumerate(buckets[k],1):
                n=sum(t[1] for t in items)
                count=Counter()
                for i,_,v,weight,rec,oldB in items:
                    count.update(v)
                    ratios[k].append(round(1e6*oldB/n))
                    moments[k].append(weight)
                    norm[k].append([z/n for z in weight])
                batch=dict(epoch=e+1,step=st,tokens=n,micros=len(items),lines=tuple(x[0] for x in items),**count)
                if k=='old':
                    r=field[19*e+st-1]
                    require(r['t']==19*e+st and all(r[z]==batch[z] for z in ['micros','tokens',*count])
                            and sha(encode([x[4] for x in items]))==r['layout'],'old step')
                bystep[k].append(batch)
    for k in lanes:
        inputs=old if k=='old' else new
        steps=bystep[k]
        src=[dict(line=i+1,p=r['p'],y=r['y'],**per[k][i]) for i,r in enumerate(inputs)]
        require(steps==data(B/'steps.csv' if k=='old' else P/f'{k}_steps.csv'),'steps '+k)
        require(src==data(B/'coverage.csv' if k=='old' else P/f'{k}_coverage.csv'),'sources '+k)
        ch=monitor[k]
        ch['same_batch']=sum(x['lines']==y['lines'] for x,y in zip(steps,bystep['old']))
        ch['same_B']=sum(x['tokens']==y['tokens'] for x,y in zip(steps,bystep['old']))
        total=sum(per[k],Counter())
        for z in per[k][0]:total[z]+=0
        lens=sizes(inputs)
        u,_=portions(moments[k])
        v,wt=portions(norm[k])
        res=dict(mode=k,distinct_moved=len(moved[k]),updates=len(steps),per_epoch=len(steps)//12,
             batch={f:span([z[f] for z in steps]) for f in ['answer','micros','tokens','signal','eos']},
             tail=span([z['tokens'] for z in steps[18::19]]),length_range=span(lens),tokens_per_epoch=sum(lens),
             squared_lengths=12*sum(n*n for n in lens),noise=sha(encode(trace[k])),shift=ch,totals=total,
             opportunities=[sum(r[j] for r in inputs)*12 for j in ('p','y')]+[len(trace[k])],
             inverse_q_ppm=u,normalized_ppm=v,normalized_mass_e9=[round(t*1e9) for t in wt],
             old_B_over_new_B_ppm=span(ratios[k]),over_nominal=sum(z['tokens']>65536 for z in steps),
             weak=[z['line'] for z in src if z['signal']<3],eos_zero=[z['line'] for z in src if not z['eos']],
             no_answer_steps=[j for j,z in enumerate(steps,1) if not z['answer']],
             signal_hist=Counter(z['signal'] for z in src),eos_hist=Counter(z['eos'] for z in src))
        require(not res['weak'] and not res['no_answer_steps'] and len(src)==309 and
            all(z['exposures']==12 for z in src) and len(steps)==228,'gate')
        out[k]=res
    require(out['old']['noise']==training['noise'],'old mask binding')
    diagnostic={}
    def pool(k,ids):
        c=Counter()
        for i in ids:
            c.update(details[k][i-1])
            c.update({f:per[k][i-1][f] for f in ('prompt','answer','eos')})
        return dict(c)

    for k in lanes:
        ss=bystep[k]
        baseline=bystep['old']
        diagnostic[k]=dict(max_abs_token_change=max(abs(v['tokens']-o['tokens']) for v,o in zip(ss,baseline)),
            changed_micros=sum(v['micros']!=o['micros'] for v,o in zip(ss,baseline)),
            flip_counts={group:pool(k,ids) for group,ids in
                         [('all',range(1,310)),('controls',sorted(same))]},
            control_EOS_flipped_sources=sum(details[k][i-1]['eos_flips']>0 for i in same),
            controls_all_12_draws_equal=sum(details[k][i-1]['same_draws']==12 for i in same),
            signal_min=min(x['signal'] for x in per[k]),eos_min=min(x['eos'] for x in per[k]))
    counts=diagnostic['paired']['flip_counts']['all']
    require(counts['prompt_flips']==counts['body_flips']==counts['eos_flips']==0 and
            counts['answer']==out['old']['totals']['answer']-counts['removed_mask']+counts['extension_mask'],'overlap')
    return out,dict(shifts_epoch_line_old_new=diff,diagnostic=diagnostic)
def main():
    a,b,same=bind()
    stats,notes=replay(a,b,same)
    diff=[n['y']-o['y'] for o,n in zip(a,b)]
    flags={k:sum(r[k] for r in b) for k in ['fits','inline','template_exact','template_text']}
    summary=dict(n=len(a),prompt=sum(x['p'] for x in a),old_answer=sum(x['y'] for x in a),
            new_answer=sum(x['y'] for x in b),delta=span(diff),shorter=sum(d<0 for d in diff),equal=diff.count(0),
            longer=sum(d>0 for d in diff),exact_controls=len(same),answer_eos_max=max(x['y'] for x in b)+1,
            issues={},state='WAIT_INDEPENDENT_REVIEW',template_counts=flags,schedules=stats)
    require(encode(summary)+b'\n'==(P/'comparison.json').read_bytes(),'summary')
    notes.update(comparison_sha256=sha(encode(summary)+b'\n'),min_window_slack=8192-640-max(x['p'] for x in a),
            answer_slack=640-summary['answer_eos_max'],shortfall=sum(min(0,d) for d in diff),extension=sum(max(0,d) for d in diff),
            same_length_changed=diff.count(0)-len(same),largest_drop=diff.index(min(diff))+1,largest_gain=diff.index(max(diff))+1)
    print(json.dumps(notes,ensure_ascii=False,sort_keys=True,indent=2))
if __name__=='__main__':main()
