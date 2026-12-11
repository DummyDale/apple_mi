"""Check the public interchange format against the repository and fresh output."""
import csv
import hashlib
import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path

from src import collect, daily_issue
from viewer.import_public import issue_record

ROOT = Path(__file__).resolve().parents[1]
HEADERS = {
    'config/aliases.csv': 'prefix sector aliases',
    'config/regions.csv': 'region aliases',
    'reference/suppliers.csv': 'supplier country region fy2023_pdf_page',
    'reference/updates.csv': 'supplier region stage source',
    'reference/facilities.csv': 'site_id supplier region facility process stage apple_link evidence_day evidence source aliases source_2',
}
NEWS = 'id version previous observed feed_date feed publisher title url companies regions facilities tags review'
STATUS = 'schema day collected coverage new_this_run day_records sources'


class Contract(unittest.TestCase):
    def test_tables(self):
        for name, fields in HEADERS.items():
            with self.subTest(name=name), (ROOT/name).open(encoding='utf-8-sig') as f:
                self.assertTrue(set(fields.split()) <= set(next(csv.reader(f))))

    def test_events(self):
        for path in sorted((ROOT/'reports/events').glob('*.jsonl')):
            for number, line in enumerate(path.read_text().splitlines(), 1):
                with self.subTest(file=path.name, line=number):
                    issue_record(line)

    def test_index(self):
        folder = ROOT/'exports'
        index = json.loads((folder/'index.json').read_bytes())
        self.assertEqual(index['schema'], 1)
        self.assertEqual(index['latest'], json.loads((folder/'latest.json').read_bytes())['day'])
        self.assertIn(index['latest'], [entry['day'] for entry in index['days']])
        for entry in index['days']:
            batch = folder/entry['day']
            self.assertEqual(json.loads((batch/'status.json').read_bytes())['day'], entry['day'])
            self.assertTrue({'news.jsonl', 'status.json'} <= entry['sha256'].keys())
            for name, digest in entry['sha256'].items():
                self.assertEqual(hashlib.sha256((batch/name).read_bytes()).hexdigest(), digest)

    def test_record(self):
        now = datetime(2026, 12, 11, 9, tzinfo=collect.KST)
        raw = b'<rss><channel><item><title>iPad</title><link>https://example.org/story</link></item></channel></rss>'
        with tempfile.TemporaryDirectory() as tmp:
            results = [('sample', list(collect.parse_feed('sample', raw, '')), None)]
            status = collect.record(Path(tmp), results, now)
            article, = collect.rows(Path(tmp)/status['day']/'news.jsonl')
            self.assertTrue(set(NEWS.split()) <= article.keys())
            self.assertTrue(set(STATUS.split()) <= status.keys())
            self.assertTrue(set('status error entries latest added rejected'.split()) <= status['sources']['sample'].keys())
            self.assertEqual(article['id'], hashlib.sha256(b'https://example.org/story').hexdigest()[:20])
            self.assertEqual(article['version'], hashlib.sha256(b'["iPad","","sample"]').hexdigest()[:16])
            self.assertIsNotNone(datetime.fromisoformat(status['collected']).tzinfo)

    def test_issue_cutoff(self):
        day = date(2026, 12, 11)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            collect.write(root/'.github/daily-news-issue.md', '$marker\n$news\n$collection')
            collect.write(root/'reports/daily'/f'{day}.md', '본문\n### 수집 현황\n검토용 상세')
            body = daily_issue.issue_body(root, day, 'example/sample')
            self.assertIn('본문', body)
            self.assertNotIn('검토용 상세', body)
