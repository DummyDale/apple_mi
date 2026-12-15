"""Decide whether today's feed collection may start on the latest main."""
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
    if not (5, 30) <= (now.hour, now.minute) < (23, 30) or not business_day(day):
        return False
    if event == 'push':
        request = root/'config/initial-run.txt'
        if not request.is_file() or request.read_text(encoding='utf-8').strip() != str(day):
            return False
    elif event not in ('schedule', 'workflow_dispatch'):
        return False
    # A recovery file is handled offline. Never race it with a late feed run.
    return not (latest_report(root, day)
                or (root/'exports'/str(day)/'status.json').exists()
                or (root/'reports/recovery'/f'{day}.json').exists())


if __name__ == '__main__':
    print('yes' if due(ROOT, datetime.now(KST), os.environ['GITHUB_EVENT_NAME']) else 'no')
