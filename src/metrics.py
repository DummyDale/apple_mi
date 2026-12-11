"""Collect only numeric observations from approved public financial sources."""
import calendar
import csv
import hashlib
import json
import re
from datetime import date, datetime
from decimal import Decimal
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

MOPS = 'https://openapi.twse.com.tw/v1/opendata/t187ap05_L'
APPLE = 'https://www.apple.com'
COMPANY_NEWS = APPLE + '/newsroom/topics/company-news/'
RELEASE = re.compile(r'/newsroom/\d{4}/\d{2}/apple-reports-(?:first|second|third|fourth)-quarter-results/')
SUPPLIERS = {'2330', '2317', '2382', '3008', '4938'}
QUARTERS = ('first', 'second', 'third', 'fourth')
LIMIT = 5_000_000


def read_public(url):
    with urlopen(Request(url, headers={'User-Agent': 'PublicNewsMonitor/1.0'}), timeout=10) as response:
        target = urlsplit(response.geturl())
        if target.scheme != 'https' or target.hostname != urlsplit(url).hostname:
            raise ValueError('unexpected source')
        data = response.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise ValueError('oversized source')
        return data.decode('utf-8-sig')


class Page(HTMLParser):
    def __init__(self, raw):
        super().__init__()
        self.links = []
        self.parts = []
        self.hidden = False
        self.feed(raw)
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden = True
        elif tag == 'a':
            self.links.append(dict(attrs).get('href') or '')

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            self.hidden = False

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def observation(source, url, entity, product, period, end, value, currency):
    return dict(source=source, url=url, entity=entity, metric='revenue', product=product,
                region='global', period=period, period_type='month' if source == 'mops' else 'fiscal_quarter',
                period_end=end.isoformat(), value=str(value), unit='currency_unit', currency=currency,
                evidence_level='공식')


def monthly(read):
    result = []
    for row in json.loads(read(MOPS)):
        code = row['公司代號']
        if code not in SUPPLIERS:
            continue
        period = row['資料年月'].strip()
        value = row['營業收入-當月營收'].replace(',', '').strip()
        if not re.fullmatch(r'\d{5}', period) or not re.fullmatch(r'-?\d+', value):
            raise ValueError('invalid MOPS period or amount')
        year, month = 1911 + int(period[:3]), int(period[3:])
        end = date(year, month, calendar.monthrange(year, month)[1])
        result.append(observation('mops', MOPS, code, 'all', end.strftime('%Y-%m'), end,
                                  int(value) * 1000, 'TWD'))
    if not result:
        raise ValueError('no matching issuers')
    return result


def quarterly(read):
    index = Page(read(COMPANY_NEWS))
    paths = [link.removeprefix(APPLE) for link in index.links]
    paths = sorted({path for path in paths if RELEASE.fullmatch(path)}, reverse=True)
    if not paths:
        raise ValueError('earnings link unavailable')
    url = APPLE + paths[0]
    page = Page(read(url))
    body = ' '.join(' '.join(page.parts).split())
    period = re.search(r'fiscal (\d{4}) (first|second|third|fourth) quarter ended ([A-Z][a-z]+ \d{1,2}, \d{4})', body)
    revenue = re.search(r'quarterly revenue of \$([\d,]+(?:\.\d+)?) (billion|million)\b', body, re.I)
    if not period or not revenue:
        raise ValueError('earnings period or amount unavailable')
    end = datetime.strptime(period[3], '%B %d, %Y').date()
    quarter = 'FY' + period[1] + '-Q' + str(QUARTERS.index(period[2]) + 1)
    value = Decimal(revenue[1].replace(',', '')) * (10**9 if revenue[2].lower() == 'billion' else 10**6)
    return [observation('apple_ir', url, 'AAPL', 'all', quarter, end, int(value), 'USD')]


def verified_categories():
    # Individually verified values from the three-month column of official financial statements.
    with Path(__file__).resolve().parents[1].joinpath('reference/apple_ir_categories.csv').open() as f:
        return [observation('apple_ir', row['url'], 'AAPL', row['product'], row['period'],
                            date.fromisoformat(row['period_end']), int(row['usd_millions']) * 10**6, 'USD')
                for row in csv.DictReader(f)]


def fetch_metrics(read=read_public):
    data, status = [], {}
    for name, source in [('mops', monthly), ('apple_ir', quarterly)]:
        try:
            values = source(read)
        except (OSError, ValueError, KeyError, IndexError, TypeError, ArithmeticError) as err:
            status[name] = {'status': 'error', 'error': type(err).__name__, 'records': 0}
        else:
            data.extend(values)
            status[name] = {'status': 'ok', 'records': len(values)}
    data.extend(verified_categories())
    return data, status


def key(fields):
    encoded = json.dumps(fields, separators=(',', ':'), ensure_ascii=False).encode()
    return hashlib.sha256(encoded).hexdigest()[:20]


def save_metrics(out, day, observed, records):
    latest = {}
    for file in sorted(out.glob('????-??-??/metrics.jsonl')):
        for line in file.read_text(encoding='utf-8').splitlines():
            entry = json.loads(line)
            latest[entry['id']] = entry
    folder = out/day
    folder.mkdir(exist_ok=True, parents=True)
    path = folder/'metrics.jsonl'
    additions = []
    for item in records:
        identity = key([item[k] for k in ('source', 'entity', 'metric', 'product', 'region',
                                          'period', 'period_type', 'unit', 'currency')])
        prior = latest.get(identity)
        if prior and all(prior.get(k) == v for k, v in item.items()):
            continue
        previous = prior['version'] if prior else None
        entry = dict(item, schema=1, id=identity, previous=previous, observed=observed,
                     version=key([item['url'], item['value'], item['period_end'], previous]))
        additions.append(json.dumps(entry, ensure_ascii=False, separators=(',', ':')) + '\n')
        latest[identity] = entry
    if additions or not path.exists():
        old = path.read_text(encoding='utf-8') if path.exists() else ''
        tmp = path.with_suffix('.tmp')
        tmp.write_text(old + ''.join(additions), encoding='utf-8')
        tmp.replace(path)
    return len(additions)
