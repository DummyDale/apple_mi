"""Import verified public metadata once when the scheduled feed batch is unavailable.

No network I/O. The ordinary index, report, issue and SMTP guards still apply.
"""
from datetime import datetime
import json

if __package__:
    from . import collect
    from .business_days import business_day, window, KST
    from .daily_issue import ROOT, latest_report
    from .check_report import article_url
else:
    import collect
    from business_days import business_day, window, KST
    from daily_issue import ROOT, latest_report
    from check_report import article_url


def restore(root, now):
    now = now.astimezone(KST)
    day = now.date()
    path = root/'reports/recovery'/f'{day}.json'
    if not (business_day(day) and 7 <= now.hour < 12 and path.is_file()) or latest_report(root, day):
        return False
    folder = root/'exports'/str(day)
    status = folder/'status.json'
    if status.exists():
        prior = json.loads(status.read_bytes())
        if prior['coverage'] != 'failed' or prior['day_records'] or 'GPT recovery' in prior['sources']:
            return False
    if any(collect.rows(folder/'news.jsonl')):
        return False
    start, end = window(day)
    items = json.loads(path.read_bytes())
    if not isinstance(items, list) or not 1 <= len(items) <= 10:
        raise ValueError('Expected 1 to 10 verified public articles')
    rows = []
    for item in items:
        if set(item) != {'title','publisher','url','published'}:
            raise ValueError('Unexpected metadata')
        dt = datetime.fromisoformat(item['published'])
        link = collect.url(item['url'])
        if (not dt.tzinfo or not start <= dt < end or not article_url(link)
                or not collect.clean(item['title']) or not collect.clean(item['publisher'])):
            raise ValueError('Invalid article date or link')
        rows.append((collect.clean(item['title']),link,dt.astimezone(KST).isoformat(timespec='seconds'),
                     collect.clean(item['publisher']),''))
    results = [('Scheduled feeds', [], 'unavailable'), ('GPT recovery', rows, None)]
    info = collect.record(root/'exports',results,now,period=(start,end))
    if not info['new_this_run']:
        raise ValueError('No new eligible public articles')
    return True


if __name__ == '__main__':
    print('yes' if restore(ROOT, datetime.now(KST)) else 'no')
