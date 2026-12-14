"""Select at most one normal collection per KST morning window."""
from datetime import datetime
import json
import os
from pathlib import Path

if __package__:
    from .daily_issue import KST, ROOT, latest_report
else:
    from daily_issue import KST, ROOT, latest_report


def due(root, now, event):
    day = now.date()
    if event == 'workflow_dispatch':
        return True
    # A late scheduler must never replace the snapshot used by today's report.
    if latest_report(root, day) or (event == 'schedule' and not 2 <= now.hour < 7):
        return False
    if event == 'push' and (root/'config/initial-run.txt').read_text().split()[:1] != [str(day)]:
        return False
    path = root/'exports'/str(day)/'status.json'
    if not path.exists():
        return True
    status = json.loads(path.read_bytes())
    prior = datetime.fromisoformat(status['collected']).astimezone(KST)
    return (status['coverage'] == 'failed' or prior.date() != day
            or prior.hour < 6 <= now.hour)


if __name__ == '__main__':
    print('yes' if due(ROOT, datetime.now(KST), os.environ['GITHUB_EVENT_NAME']) else 'no')
