import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from src import collect


class Origins(unittest.TestCase):
    def test_feed_links(self):
        raw = b'''<rss><channel>
          <item><title>iPhone launch</title><link>https://news.google.com/rss/articles/one</link>
          <source url="https://publisher.example/">Publisher</source></item>
          <item><title>iPad launch</title><link>https://publisher.example/news/ipad</link></item>
          <item><title>Mac launch</title><link>https://publisher.example/archive/2026/12/</link></item>
          </channel></rss>'''
        with tempfile.TemporaryDirectory() as tmp, patch('src.collect.urlopen', side_effect=AssertionError):
            now = datetime(2026, 12, 11, 10, tzinfo=collect.KST)
            items = list(collect.parse_feed('sample', raw, ''))
            status = collect.record(Path(tmp), [('sample', items, None)], now)
            relay, direct, archive = collect.rows(Path(tmp)/status['day']/'news.jsonl')
            self.assertEqual(relay['domain'], 'publisher.example')
            self.assertFalse(relay['origin_url'])
            self.assertEqual(direct['origin_url'], direct['url'])
            self.assertFalse(archive['origin_url'])
            self.assertEqual(status['origin_relay_skipped'], status['origin_failed'])
            self.assertEqual((status['origin_resolved'], status['origin_failed']), (1, 2))
            self.assertEqual(collect.record(Path(tmp), [('sample', items, None)], now)['origin_failed'], 0)

    def test_http_publisher_homepage(self):
        fields = collect.origin_fields('https://news.google.com/rss/articles/x', 'http://example.org')
        self.assertEqual(fields, dict(domain='example.org', origin_url=''))

    def test_missing_or_invalid_source(self):
        for source in ('', 'ftp://example.org', 'https://name@example/a'):
            self.assertEqual(collect.origin_fields('https://news.google.com/rss/articles/x', source),
                             {'origin_url': '', 'domain': ''})
