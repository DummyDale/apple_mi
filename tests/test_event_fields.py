import json
import unittest

from src.collect import ROOT, rows, url
from src.signals import COMPONENTS, PRODUCTS
from viewer.import_public import issue_record


def validate(entry):
    for key, allowed in (
        ('axis', ('strategy', 'market', 'vendor')),
        ('level', ('긴급', '중요', '참고')),
        ('evidence_level', ('공식', '리포트', '보도', '루머')),
    ):
        if key in entry and entry[key] not in allowed:
            raise ValueError(key)
    for key, allowed in [('product', {*PRODUCTS, 'other'}), ('components', COMPONENTS)]:
        if key in entry and (not isinstance(entry[key], list)
                             or not all(isinstance(v, str) and v in allowed for v in entry[key])):
            raise ValueError(key)
    if 'sources' in entry:
        sources = entry['sources']
        if not isinstance(sources, list):
            raise ValueError('sources')
        for source in sources:
            if not isinstance(source, dict) or not isinstance(source.get('label'), str) or not source['label'].strip():
                raise ValueError('source label')
            if not isinstance(source.get('url'), str) or not url(source['url']):
                raise ValueError('source url')


class EventFields(unittest.TestCase):
    def test_all_records(self):
        news_ids = set()
        for batch in (ROOT/'exports').glob('*/news.jsonl'):
            news_ids.update(a['id'] for a in rows(batch))
        for path in (ROOT/'reports/events').glob('*.jsonl'):
            for line in path.read_text().splitlines():
                _, entry = issue_record(line)
                validate(entry)
                if 'axis' in entry:
                    self.assertTrue(set(entry['article_ids']) <= news_ids)
                    self.assertEqual(issue_record(json.dumps(entry))[1], entry)

    def test_malformed(self):
        for bad in ({'axis': 'other'}, {'product': 'mac'}, {'components': ['misc']},
                    {'sources': {}}, {'sources': [{'label': '보도', 'url': 'http://example.org'}]}):
            with self.assertRaises(ValueError):
                validate(bad)
