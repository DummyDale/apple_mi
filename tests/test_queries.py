import json
import unittest
from datetime import date

from src import collect


class Queries(unittest.TestCase):
    def test_shape_and_expiry(self):
        cfg = json.loads((collect.ROOT/'config/sources.json').read_text())
        self.assertTrue(all(len(item) == 3 for item in cfg['search'].values()))
        self.assertIn('Search/Battery', collect.sources(date(2026, 12, 20)))
        self.assertNotIn('Search/Battery', collect.sources(date(2026, 12, 21)))
        self.assertIn('Search/Sales iPad', collect.sources(date(2026, 12, 21)))

    def test_regional_filter(self):
        matcher = collect.Matcher()
        for name in ('Japan', 'Japan JV', 'US Facilities'):
            self.assertIsNone(collect.classify('Search/'+name, 'TSMC fab capacity', '', matcher))
            self.assertIsNotNone(collect.classify('Search/'+name, 'TSMC fab for iPhone', '', matcher))

    def test_sales_queries(self):
        from urllib.parse import parse_qs, urlsplit
        for product in ('iPhone', 'Mac', 'iPad'):
            query = parse_qs(urlsplit(collect.sources()['Search/Sales '+product]).query)['q'][0]
            self.assertIn('when:1d', query)
            self.assertIn('sell-through', query)
            self.assertIn('"build plan"', query)
            self.assertNotIn('Counterpoint', query)

    def test_india_two_conditions(self):
        query = json.loads((collect.ROOT/'config/sources.json').read_bytes())['search']['India'][2]
        self.assertEqual(query.count('('), 2)
        self.assertIn('Tata Electronics', query)
        self.assertIn('(Apple OR iPhone)', query)
