"""Index only. Labels are historical evidence votes, never output judgments."""
from audit import *
def panel(d,rows):
    L=d['ledger'];I=d['idx']['rows'];R=d['receipt']
    Q=ix(d['queue'],'row_key',266)
    need(set(Q)==set(I)==set(L['accepted'])==set(L['row_audit']),'QUEUE')
    need(R['status']=='IMPORTED' and R['review_protocol']==L['review_protocol']=='gmem-ai-gemini-grok-chatgpt-v2'
         and R['final_decision_counts']==L['final_decision_counts']==C(L['accepted'].values()),'V2')
    need(sha((ROOT/json.loads((HERE/'inputs.json').read_text())['queue'][0]).read_bytes())==L['content_sha256']==R['content_sha256'],'CONTENT')
    q=ix(d['q'],'uid',454)
    metrics=ix([x for x in d['metrics'] if x['method']=='DF' and x['arm']=='value_label_time_scope' and x['INTACT-H']=='True'],'uid',57)
    anchors=(HERE/'anchors.txt').read_text().splitlines()
    need(len(anchors)==len(rows)==57,'ANCHORS')
    lookup={}
    for k,a in I.items():
        u,act=a['uid'],a['action_id']
        need(a['group_key']==q[u]['group_key'] and a['task']==Q[k]['task']=='T2' and a['view']==Q[k]['view']=='H' and
             act==Q[k]['action_id'] and q[u]['view_hash']==Q[k]['visible_hash'] and L['accepted'][k]==L['row_audit'][k]['final'],'BIND')
        lookup[u,act]=k
    table=['seq\taction\trow_key\tv2\tflag\tanchor\tnote']
    stats=collections.defaultdict(C);flagged=0
    for seq,r in enumerate(rows,1):
        u=r['uid'];a=anchors[seq-1].split('|')
        need(len(a)==len(r['add']),'N_ANCHOR')
        items=[('REMOVE' if j in r['plan']['drop'] else 'KEEP',j,x) for j,x in enumerate(r['x']['O'])]
        items.extend(('ADD',j,x) for j,x in enumerate(r['add']))
        yes=True;addyes=True;review=False
        for mode,j,x in items:
            act=mode+':'+str(j)
            k=lookup.pop((u,act));y=L['accepted'][k]
            need(Q[k]['item']==x,'ITEM')
            stats[mode][y]+=1;yes &= y=='YES'
            flag='';anchor='O'+str(j);note=''
            if mode=='ADD':
                addyes &= y=='YES'
                anchor,note=a[j].lstrip('!').split(' ',1)
                for z in map(int,anchor[1:].split(',')):
                    need(r['x'][anchor[0]][z][0]==('assistant' if (seq,j)==(3,0) else 'user'),'TURN')
                if a[j].startswith('!'):
                    flag='CHECK';flagged+=1
                    stats['risk'][y]+=1
                review |= bool(flag) or y!='YES'
            table.append('\t'.join(map(str,[seq,act,k,y,flag,anchor,note])))
        need((metrics[u]['PRIMARY-EXP-H']=='True')==yes,'OLD18')
        stats['groups']['all_yes']+=yes
        stats['groups']['add_yes']+=addyes
        stats['groups']['check_add']+=review
    need(not lookup,'MISSING')
    stats['groups']['flags']=flagged
    return '\n'.join(table)+'\n',stats
if __name__=='__main__':
    d=read();t,s=panel(d,check(d)['dev'])
    print(wire(s)); print(sha(t.encode()))
