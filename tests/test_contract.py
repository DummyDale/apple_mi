import csv
import hashlib
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.collect import KST, ROOT, parse_feed, record
from viewer.import_public import issue_record


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


class Contract(unittest.TestCase):
    def test_events(self):
        files = list((ROOT/'reports/events').glob('*.jsonl'))
        self.assertTrue(files)
        for path in files:
            for n, line in enumerate(path.read_text(encoding='utf8').splitlines(), 1):
                with self.subTest(path=path.name, line=n):
                    validate_optional(issue_record(line)[1])

    def test_files(self):
        headers = {
            'config/aliases.csv': 'prefix sector aliases',
            'config/regions.csv': 'region aliases',
            'reference/suppliers.csv': 'supplier country region fy2023_pdf_page',
            'reference/updates.csv': 'supplier region stage source',
            'reference/facilities.csv': ('site_id supplier region facility process stage '
                                         'apple_link evidence_day evidence source aliases source_2'),
        }
        for name, fields in headers.items():
            with (ROOT/name).open(encoding='utf-8-sig') as f:
                self.assertLessEqual(set(fields.split()), set(next(csv.reader(f))))
        self.check_exports(ROOT/'exports')

    def check_exports(self, root):
        index = read(root/'index.json')
        self.assertEqual(index['schema'], 1)
        self.assertEqual(read(root/'latest.json')['day'], index['latest'])
        self.assertIn(index['latest'], [x['day'] for x in index['days']])
        for item in index['days']:
            folder = root/item['day']
            self.assertLessEqual({'news.jsonl', 'status.json'}, item['sha256'].keys())
            for name, expected in item['sha256'].items():
                self.assertEqual(hashlib.sha256((folder/name).read_bytes()).hexdigest(), expected)
            status = read(folder/'status.json')
            self.assertEqual(status['schema'], 1)
            self.assertEqual(status['day'], folder.name)
            self.assertIsNotNone(datetime.fromisoformat(status['collected']).utcoffset())
            self.assertIn(status['coverage'], ('ok', 'partial', 'failed'))
            self.assertIs(type(status['new_this_run']), int)
            for stat in status['sources'].values():
                self.assertIn(stat['status'], ('ok', 'undated', 'error', 'stale'))
                self.assertLessEqual(set('error entries latest added rejected'.split()), stat.keys())
            lines = (folder/'news.jsonl').read_text(encoding='utf8').splitlines()
            self.assertEqual(status['day_records'], len(lines))
            for line in lines:
                a = json.loads(line)
                keys = 'id version previous observed feed_date feed publisher title url companies regions tags review'
                self.assertLessEqual(set(keys.split()), a.keys())
                raw = json.dumps([a['title'], a['feed_date'] or '', a['publisher']],
                                 ensure_ascii=False, separators=(',', ':'))
                self.assertEqual(a['id'], hashlib.sha256(a['url'].encode()).hexdigest()[:20])
                self.assertEqual(a['version'], hashlib.sha256(raw.encode()).hexdigest()[:16])

    def test_sample(self):
        xml = (b'<rss><item><title>iPhone</title><link>https://example.org/n</link>'
               b'<description>transient sample</description></item></rss>')
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            result = record(root, [('sample', list(parse_feed('sample', xml, '')), None)],
                            datetime(2026, 12, 9, tzinfo=KST))
            self.assertEqual(result['day_records'], 1)
            self.check_exports(root)
            for path in root.rglob('*'):
                if path.is_file():
                    self.assertNotIn('transient sample', path.read_text(encoding='utf8'))


def validate_optional(entry):
    import math
    from src.collect import TOPICS

    def string(x):
        return isinstance(x, str) and bool(x.strip())

    products = entry.get('products', [])
    if not isinstance(products, list) or not all(map(string, products)):
        raise ValueError('products')
    if 'category' in entry and (not string(entry['category']) or entry['category'] not in TOPICS):
        raise ValueError('category')
    if 'evidence_level' in entry and entry['evidence_level'] not in ('공식','보도','루머','분석가'):
        raise ValueError('evidence_level')
    values = entry.get('numeric', [])
    if not isinstance(values, list):
        raise ValueError('numeric')
    for row in values:
        if not isinstance(row, dict) or not all(string(row.get(k)) for k in ('metric','unit','period','scope')):
            raise ValueError('numeric labels')
        if not {'prev','new'} <= row.keys():
            raise ValueError('numeric keys')
        numbers = [row[k] for k in ('prev','new') if row[k] is not None]
        if not numbers or not all(type(x) in (int,float) and math.isfinite(x) for x in numbers):
            raise ValueError('numeric values')


class OptionalFields(unittest.TestCase):
    def test_optional(self):
        row = dict(metric='출하',prev=None,new=10,unit='대',period='2026',scope='예시')
        entry = dict(topic_id='ipad-shipment',title='출하',date='2026-12-09',status='신규',
                     fact='예시',impact='미확인',check='변화',url='https://example.org/n',
                     article_ids=[],products=['iPad'],category='판매·생산',
                     evidence_level='보도',numeric=[row])
        validate_optional(issue_record(json.dumps(entry))[1])
        for bad in [dict(products='iPad'),dict(category='unknown'),dict(evidence_level='기타'),
                    dict(numeric={}),dict(numeric=[{}]),dict(numeric=[dict(row,new=True)]),
                    dict(numeric=[dict(row,new=None)]),dict(numeric=[dict(row,unit='')])]:
            with self.assertRaises(ValueError):
                validate_optional(dict(entry,**bad))
