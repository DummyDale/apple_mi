import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from src.collect import KST, parse_feed, record, rows

NOW = datetime(2026, 12, 9, 10, tzinfo=KST)
ITEM = ('iPhone', 'https://example.org/item', NOW.isoformat(), 'Daily', '')
GOOD = ('Daily', [ITEM], None)
BAD = ('Unavailable', [], 'timeout')


class Feeds(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.day = self.root/'2026-12-09'

    def collect(self, *feeds):
        return record(self.root, feeds, NOW)

    def test_undated(self):
        s = self.collect(GOOD, ('Nikkei Asia', [(*ITEM[:2], '', *ITEM[3:])], None))
        self.assertEqual(s['coverage'], 'ok')
        self.assertEqual(s['sources']['Nikkei Asia']['status'], 'undated')
        self.assertTrue(s['sources']['Nikkei Asia']['note'])

    def test_partial(self):
        self.assertEqual(self.collect(GOOD, BAD)['coverage'], 'partial')

    def test_failed(self):
        self.assertEqual(self.collect(BAD)['coverage'], 'failed')

    def test_date_namespace(self):
        xml = b'<rss xmlns:dc="urn:dc"><item><dc:date>2026-12-07</dc:date></item></rss>'
        self.assertTrue(next(parse_feed('Nikkei Asia', xml, ''))[2])

    def test_publications(self):
        xml = b'<rss><item><title>iPad</title><link>https://news.google.com/a</link><source url="https://paper.example">24/7 Wall St.</source></item></rss>'
        self.collect(('Search/A', list(parse_feed('Search/A', xml, '')), None),
                     ("Tom's Hardware", [(*ITEM[:3], 'https://cdn.example/a.jpg', '')], None),
                     ('Search/B', [('iPad', 'https://news.google.com/b', '', 'https://paper.example/', ''),
                                   ('iPad', 'https://news.google.com/c', '', '디일렉', '')], None))
        a, b, c, d = rows(self.day/'news.jsonl')
        self.assertEqual((a['publisher_norm'], a['domain']), ('24/7 Wall St.', 'paper.example'))
        self.assertEqual((b['publisher_norm'], b['domain']), ("Tom's Hardware", 'example.org'))
        self.assertTrue(b['publisher'].endswith('.jpg'))
        self.assertEqual(c['publisher_norm'], 'paper.example')
        self.assertEqual(d['publisher_norm'], 'The Elec')

    def test_queries(self):
        from src.collect import ROOT, sources
        cfg = json.loads((ROOT/'config/sources.json').read_text())
        self.assertTrue(all(isinstance(v,list) and len(v)==3 for v in cfg['search'].values()))
        self.assertIn('Search/Battery', sources('2026-12-31'))
        self.assertNotIn('Search/Battery', sources('2027-01-01'))
        self.assertTrue(self.collect(('x',[ITEM]*100,None))['sources']['x']['saturated'])
        self.assertFalse(self.collect(GOOD)['sources']['Daily']['saturated'])

    def test_schedule(self):
        from src.status import should_collect
        from src.collect import ROOT
        workflow = (ROOT/'.github/workflows/daily.yml').read_text()
        for cron in ('17 21 * * *','47 1 * * *'):
            self.assertIn(cron, workflow)
        self.assertTrue(should_collect(self.root,self.day.name,'schedule'))
        for feeds, expected in [([GOOD],False), ([GOOD,BAD],False), ([BAD],True)]:
            self.collect(*feeds)
            self.assertEqual(should_collect(self.root,self.day.name,'schedule'),expected)
            self.assertTrue(should_collect(self.root,self.day.name,'workflow_dispatch'))

    def test_repeat(self):
        first = self.collect(GOOD)
        second = self.collect(GOOD)
        self.assertGreater(second['collected'],first['collected'])
        self.assertEqual((second['new_this_run'],second['day_records']),(0,1))

    def test_group_and_refresh(self):
        first = ('LG엔솔 공장 재가동','https://one.example/a',NOW.isoformat(),'One','')
        second = ('LG에너지솔루션 13곳 생산재개','https://two.example/a',NOW.isoformat(),'Two','')
        self.collect(('x',[first],None))
        original = (self.day/'news.jsonl').read_bytes()
        self.collect(('x',[second],None))
        self.assertTrue((self.day/'news.jsonl').read_bytes().startswith(original))
        a,b = rows(self.day/'news.jsonl')
        self.assertEqual(a['event_key'],b['event_key'])
        self.assertNotEqual(a['title_key'],b['title_key'])
        self.assertEqual([a['outlets'],b['outlets']],[1,2])
        group, = rows(self.day/'headlines.jsonl')
        self.assertEqual(group['publishers'],['One','Two'])

    def test_title_and_quota(self):
        from src.collect import title_key,shortlist
        self.assertEqual(title_key('iPad! - Daily','Daily'),title_key('IPAD','Other'))
        result = shortlist([dict(tags=['common'])]*50+[dict(tags=['rare'])]*4)
        self.assertEqual(len(result),40)
        self.assertEqual(sum('rare' in a['tags'] for a in result),3)

    def test_tiers(self):
        domains = ['unknown.example','news.reuters.com','www.apple.com','tradingview.com','fakeapple.com']
        items = [('iPhone Duo shortage','https://'+d+'/n','','Daily','') for d in domains]
        self.collect(('x',items,None))
        articles = list(rows(self.day/'news.jsonl'))
        self.assertEqual([a['tier'] for a in articles],list('CBADC'))
        self.assertEqual([a['review'] for a in articles],[3,3,3,1,3])
        best, = rows(self.day/'headlines.jsonl')
        self.assertEqual(best['id'],articles[2]['id'])

    def test_alert_conditions(self):
        from src.collect import alert_reasons
        base = dict(review=3,tier='B',outlets=1,products=['iPad'],companies=[],facilities=[])
        for changes, expected in [
            ({},True), ({'tier':'A'},True), ({'review':2},False),
            ({'tier':'C'},False), ({'tier':'C','outlets':2},True),
            ({'products':[]},False), ({'products':[],'companies':['Other']},False),
            ({'products':[],'companies':['Core']},True),
            ({'products':[],'facilities':['site']},True),
        ]:
            self.assertEqual(bool(alert_reasons(dict(base,**changes),{'Core'})),expected)

    def test_alert_group(self):
        items = [('LG엔솔 공장 재가동','https://example.org/'+p,'',p,'') for p in ('One','Two')]
        self.collect(('x',items,None))
        for a in rows(self.day/'news.jsonl'):
            self.assertIs(a['alert'],True)
            self.assertIn('outlets:2',a['alert_reason'])
        review = (self.day/'review.md').read_text()
        self.assertIn('긴급 후보 1건',review)
        self.assertEqual(review.count('LG엔솔 공장 재가동'),1)
