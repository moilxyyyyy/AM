import sys,subprocess,json
from pathlib import Path
from test_cpu import Test,PIN
Test.setUpClass()
try:
 w=Test.dest
 def run(name,*args):
    return subprocess.check_output([sys.executable,'-B','boundarydiag/'+name+'.py',str(w),PIN,*map(str,args)],text=True)
 print(run('audit_boundary'))
 table=[json.loads(l) for l in run('evaluate').splitlines()]
 if len(table)!=48:raise ValueError("pairs")
 print('pairs',len(table))
 lab=Test.w/'labels.jsonl'
 result=Test.w/'result.json'
 with lab.open('w') as f:
    for row in table:
        for m in ('natural','early'):
            print(json.dumps(dict(binding=row[m]['binding'],fact='no',reason='mock',
                omission=False,repeat=False,invented=False,stale=False,wrong_topic=False,fragment=True)),file=f)
 result.write_text(run('evaluate',lab))
 decision=run('check_report',lab,result).strip()
 if decision!='STOP_PULSE':raise ValueError('decision')
 print('CLI mock',decision)
finally:Test.tearDownClass()
