import unittest

from src.evidence import evidence, attach_outlets


class Evidence(unittest.TestCase):
    def test_labels_and_outlets(self):
        def article(host, title):
            a = dict(domain=host, publisher=host, title=title, id='x', observed='2026-12-11',
                     feed_date=None, axis='market', product=['iphone'])
            a.update(evidence(a))
            return a
        first = article('www.idc.com', 'iPhone shipments rise 3% - www.idc.com')
        second = article('reuters.com', 'iPhone shipments rise 3%')
        third = article('apple.com.example', 'iPhone shipments rise 8%')
        self.assertEqual(first['event_key'], second['event_key'])
        self.assertNotEqual(first['event_key'], third['event_key'])
        self.assertEqual(first['evidence_level'], '리포트')
        self.assertEqual(third['tier'], 'unrated')
        self.assertEqual(article('9to5mac.com', 'Rumor: iPad launch')['evidence_level'], '루머')
        attach_outlets([first, second, third], [first, second])
        self.assertEqual(first['outlets'], ['reuters.com', 'www.idc.com'])
        self.assertNotIn('outlets', third)
