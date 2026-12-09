import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(__file__).resolve().parents[1]/'exports'
KST = timezone(timedelta(hours=9))


def should_collect(out, day, event):
    path = out/day/'status.json'
    return (event == 'workflow_dispatch' or not path.exists()
            or json.loads(path.read_text())['coverage'] == 'failed')


def check(out):
    latest = json.loads((out/'latest.json').read_text())
    sources = json.loads((out/latest['day']/'status.json').read_text())['sources']
    for name, item in sources.items():
        if item['status'] in ('error', 'stale'):
            print('::warning::'+name+' '+item['status']+' '+str(item['error']))
    core = ('Apple US', 'MacRumors', '9to5Mac', 'AppleInsider')
    if latest['coverage'] == 'failed' or all(sources.get(k, {}).get('status') == 'error' for k in core):
        sys.exit('Core coverage unavailable. Failure record preserved.')


if __name__ == '__main__':
    if sys.argv[1:2] == ['--due']:
        due = should_collect(OUT, datetime.now(KST).date().isoformat(), sys.argv[2])
        print('due='+str(due).lower())
    else:
        check(OUT)
