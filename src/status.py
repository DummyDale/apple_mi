import json,sys
from pathlib import Path
out=Path(__file__).resolve().parents[1]/'exports'
d=json.loads((out/'latest.json').read_text())
s=json.loads((out/d['day']/'status.json').read_text())['sources']
for k,v in s.items():
    if v['status'] in ('error','stale'):print('::warning::'+k+' '+v['status']+' '+str(v['error']))
if d['coverage']=='failed' or all(s.get(k,{}).get('status')=='error' for k in ('Apple US','MacRumors','9to5Mac','AppleInsider')):
    sys.exit('Core coverage unavailable. Failure record preserved.')
