import unittest
from pathlib import Path

from src.check_report import warnings


class Report(unittest.TestCase):
    def test_first_edition(self):
        report = Path('reports/daily/2026-12-11-v3.md').read_text()
        self.assertEqual(list(warnings(report)), [])
        self.assertEqual(report.count('**핵심 반도체 · '), 4)
        self.assertEqual(report.split('### ')[-1].splitlines()[0], '수집 현황')

    def test_missing_links_and_listing(self):
        sample = '- 기사 ID\n| 시장 | [보도] [매체](https://example.org/archive/2026/12/) |\n### 수집 현황\n- 상세'
        self.assertEqual([n for n, _ in warnings(sample)], [1, 1, 2])

    def test_labelled_relay(self):
        item = '- 항목 [보도] [수집 링크](https://news.google.com/rss/articles/abc)'
        self.assertTrue(list(warnings(item)))
        self.assertFalse(list(warnings(item+' [원문 미확인]')))
        self.assertTrue(list(warnings(item.replace('rss/articles/abc','')+' [원문 미확인]')))

    def test_fourth_edition(self):
        body = Path('reports/daily/2026-12-11-v4.md').read_text()
        self.assertFalse(list(warnings(body)))
        for label in ('TSMC', 'Ebara', 'Managed Financing', '병목 부품', '기타', '### 지켜볼 것'):
            self.assertIn(label, body)
