import json, tempfile, unittest
from pathlib import Path
from datetime import datetime,timedelta
from src.collect import Matcher,parse_feed,record,url,rows,KST,classify,stamp

class Tests(unittest.TestCase):
    def test_region(self):
        m=Matcher()
        r=classify('local','熊本で停電','',m)
        self.assertEqual(r['companies'],[])
        self.assertIn('Kumamoto',r['regions'])
        self.assertIn('Sony Corporation',m.by_region['Kumamoto'])
        self.assertLessEqual(r['review'],2)
        self.assertIn('Hon Hai',classify('local','鴻海訂單','',m)['companies'][0])
    def test_verified_facility_alias(self):
        article = classify('local', '合志市で停電', '', Matcher())
        self.assertEqual(article['facilities'], ['avsm-koshi'])
        self.assertEqual(article['companies'], [])
        self.assertEqual(article['review'], 3)
    def test_links(self):
        self.assertEqual(url('https://test.org/a?utm_source=x&id=97#f'),'https://test.org/a?id=97')
        for s in ['file:///a','javascript:123','https://x@y/a','https://x/<bad>']:
            self.assertFalse(url(s))
    def test_atom(self):
        raw=b'<feed xmlns="urn:atom"><entry><title>New Mac</title><link rel="enclosure" href="photo"/><link href="https://test.org/news"/></entry></feed>'
        self.assertEqual(next(parse_feed('a',raw,''))[1],'https://test.org/news')
    def test_rss(self):
        raw=b'<rss><channel><item><title>iPad</title><link>https://test.org/ipad</link><pubDate>Mon, 7 Dec 2026 01:00:00 GMT</pubDate></item></channel></rss>'
        self.assertEqual(next(parse_feed('a',raw,''))[2],'2026-12-07T10:00:00+09:00')
        self.assertEqual(stamp('unknown'),'')
    def test_xml(self):
        with self.assertRaises(ValueError):list(parse_feed('a',b'<!DOCTYPE rss><rss/>',''))
    def test_history(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            now=datetime(2026,12,7,9,tzinfo=KST)
            def run(title,when,fail=False):
                a=(title,'https://test.org/a',now.isoformat(),'publisher','')
                return record(root,[('a',[a,a],None),('b',[],'HTTP 403')] if not fail else [('b',[],'timeout')],when)
            self.assertEqual(run('iPhone',now)['coverage'],'partial')
            self.assertEqual(run('iPhone',now)['new_this_run'],0)
            later=now+timedelta(days=2)
            self.assertEqual(run('iPhone corrected',later)['new_this_run'],1)
            self.assertEqual(run('',later,True)['coverage'],'failed')
            x=list(rows(root/'2026-12-09/news.jsonl'))[0]
            self.assertTrue(x['previous'])
            self.assertEqual(len(json.loads((root/'index.json').read_text())['days']),2)
