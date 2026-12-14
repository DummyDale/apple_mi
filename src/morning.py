"""One scheduled collection during the 06 KST hour, including scheduler delays."""
from datetime import datetime
import os

if __package__:
    from .business_days import KST, business_day
    from .daily_issue import ROOT, latest_report
else:
    from business_days import KST, business_day
    from daily_issue import ROOT, latest_report


def due(root, now, event):
    now = now.astimezone(KST)
    day = now.date()
    if event not in ('schedule', 'workflow_dispatch') or now.hour != 6 or not business_day(day):
        return False
    return not (latest_report(root, day) or (root/'exports'/str(day)/'status.json').exists())


if __name__ == '__main__':
    print('yes' if due(ROOT, datetime.now(KST), os.environ['GITHUB_EVENT_NAME']) else 'no')
