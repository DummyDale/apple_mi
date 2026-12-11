import json
import tempfile
import unittest
from pathlib import Path

from src.daily_issue import unreviewed_headlines


class Preview(unittest.TestCase):
    def test_axis_product_order_and_legacy_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            items = [
                dict(id='a', title='iPad data', axis='market', product=['ipad']),
                dict(id='b', title='Siri update', axis='strategy', product=['services']),
                dict(id='c', title='iPhone launch', axis='strategy', product=['iphone']),
                dict(id='d', title='Old Mac article', tags=['Mac']),
            ]
            for item in items:
                item['url'] = 'https://example.org/collected/' + item['id']
            items[1]['origin_url'] = 'https://example.org/original'
            (folder/'news.jsonl').write_text('\n'.join(map(json.dumps, items)))
            text = unreviewed_headlines(folder, items)
            self.assertLess(text.index('iPhone launch'), text.index('Siri update'))
            self.assertLess(text.index('Siri update'), text.index('iPad data'))
            self.assertIn('https://example.org/original', text)
            self.assertIn('https://example.org/collected/d', text)
