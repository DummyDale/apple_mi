import unittest
from src.collect import Matcher, classify, products, event_key


class Labels(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = Matcher()

    def test_false_alarms(self):
        for title, info in [
            ('Apple Home Collection: Three More Accessories Now Available to Order', 'shortage'),
            ('長崎県の停電情報', ''), ('熊本県でM4.5の地震', ''), ('熊本地震 防災', ''),
            ('熊本県内総生産 地震復旧', ''), ('VMware Sues Rimini Street', 'Broadcom outage'),
            ('熊本で停電', 'Sony iPhone'),
        ]:
            self.assertLessEqual(classify('local', title, info, self.m)['review'], 2, title)
        for city in ('Phoenix', 'Austin', 'Peoria'):
            self.assertIsNone(classify('local', city+' outage', '', self.m))
        self.assertIn('Arizona', classify('local','TSMC Phoenix outage','',self.m)['regions'])

    def test_tags(self):
        for title, tag in [('DRAM supply', '메모리·부품가격'), ('tariff', '관세·규제'),
                           ('guidance', '실적·가이던스'), ('flicker', '소비자·품질'),
                           ('단종', '출시·단종'), ('Gurman', 'IB·조사기관')]:
            self.assertIn(tag, classify('x','iPad '+title,'',self.m)['tags'])
        title = 'Apple Music launches Replay'
        a = classify('Apple US',title,'',self.m)
        self.assertIn('서비스·콘텐츠',a['tags'])
        self.assertEqual(a['review'],1)
        self.assertIsNone(classify('other',title,'',self.m))

    def test_models_and_numbers(self):
        self.assertEqual(products('iPhoneDuo iPhone 18e iPhone18ProMax iPad mini M5 Pro A20'),
                         ['iPhone Duo','iPhone 18e','iPhone 18 Pro Max','iPad mini','M5 Pro','A20'])
        a = classify('x','iPhone Fold 150만~200만 대','supply 350만 대',self.m)
        self.assertEqual(a['numbers'],[{'text':'150만~200만 대'}])

    def test_recovery(self):
        keys = []
        for t in ['LG엔솔 공장 재가동','LG에너지솔루션 13곳 생산 재개']:
            a = classify('x',t,'',self.m)
            self.assertEqual(a['review'],3)
            keys.append(event_key(dict(a,title=t,feed_date='2026-12-08')))
        self.assertEqual(*keys)

    def test_location_context(self):
        self.assertLess(classify('x','熊本 M4 地震','',self.m)['review'],3)
        self.assertIn('amkor-peoria',classify('x','Amkor Peoria outage','',self.m)['facilities'])
        self.assertIn('iPhone Duo',classify('x','iPhoneDuo with Apple Music','',self.m)['products'])
