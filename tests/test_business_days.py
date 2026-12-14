import json
import tempfile
import unittest
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote_plus

from src import business_days as days, collect, morning, recovery, send_newsletter as mail


class Schedule(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = datetime(2026,12,28,6,33,tzinfo=days.KST)

    def test_windows(self):
        for day, previous, hours in [('2026-12-15','2026-12-14',24),
                                     ('2026-12-21','2026-12-18',72),
                                     ('2026-12-28','2026-12-24',96),
                                     ('2027-01-04','2026-12-31',96),
                                     ('2027-02-10','2027-02-05',120)]:
            start,end = days.window(date.fromisoformat(day))
            self.assertEqual(start.isoformat(),previous+'T06:00:00+09:00')
            self.assertEqual(end.isoformat(),day+'T06:00:00+09:00')
            self.assertEqual(end-start,timedelta(hours=hours))
            query = collect.sources(end.date())['Search/Sales iPad']
            self.assertIn(f'when:{hours+1}h',unquote_plus(query))

    def test_holiday_and_weekend(self):
        for day in ('2026-12-25','2026-12-26','2026-12-27','2027-02-09'):
            at = datetime.fromisoformat(day+'T06:00:00+09:00')
            for event in ('schedule','workflow_dispatch','push'):
                self.assertFalse(morning.due(self.root,at,event))
                self.assertIsNone(mail.choose_day('send','',at.replace(hour=8),event,day))
        with patch.dict(days.CALENDAR,extra=['2026-12-28']):
            self.assertFalse(morning.due(self.root,self.now,'schedule'))
            self.assertEqual(days.window(date(2026,12,29))[0].day,24)

    def test_single_attempt(self):
        self.assertTrue(morning.due(self.root,self.now.astimezone(timezone.utc),'schedule'))
        for hour in (2,5,7,8,11,15,20):
            self.assertFalse(morning.due(self.root,self.now.replace(hour=hour),'schedule'))
        folder=self.root/'exports/2026-12-28'
        folder.mkdir(parents=True)
        (folder/'status.json').write_text('{"coverage":"failed"}')
        self.assertFalse(morning.due(self.root,self.now,'schedule'))
        with patch.object(collect,'urlopen',side_effect=TimeoutError) as io:
            self.assertEqual(collect.fetch(('test','https://example.org'))[2],'TimeoutError')
            io.assert_called_once()

    def test_boundary_filter(self):
        start,end = days.window(self.now.date())
        second=timedelta(seconds=1)
        values=[start-second,start,start+timedelta(days=2),end-second,end,end+second,None]
        items=[('iPhone',f'https://example.org/{i}',d.isoformat() if d else '','Media','')
               for i,d in enumerate(values)]
        result=collect.record(self.root,[('Test',items,None)],self.now,period=(start,end))
        self.assertEqual(result['day_records'],3)
        self.assertEqual(result['sources']['Test']['undated'],1)
        self.assertEqual(result['sources']['Test']['outside_window'],3)
        self.assertEqual(result['window_start'],start.isoformat())
        self.assertEqual(result['window_end'],end.isoformat())

    def test_offline_recovery(self):
        now=self.now.replace(hour=7)
        target=self.root/'reports/recovery/2026-12-28.json'
        target.parent.mkdir(parents=True)
        item=dict(title='Apple iPhone orders',publisher='Media',url='https://example.org/story',
                  published='2026-12-28T06:00:00+09:00')
        target.write_text(json.dumps([item]))
        self.assertFalse(recovery.restore(self.root,self.now))
        with self.assertRaises(ValueError):
            recovery.restore(self.root,now)
        item['published']='2026-12-25T11:00:00+09:00'
        target.write_text(json.dumps([item]))
        with patch.object(collect,'urlopen',side_effect=AssertionError):
            self.assertTrue(recovery.restore(self.root,now))
            self.assertFalse(recovery.restore(self.root,now))
        latest=json.loads((self.root/'exports/latest.json').read_bytes())
        self.assertEqual(latest['coverage'],'partial')
        self.assertEqual(latest['records'],1)
        self.assertEqual(len(latest['batch']),16)

    def test_failed_feed_to_verified_mail(self):
        from src import newsletter
        import shutil
        day = self.now.date()
        out = self.root/'exports'
        collect.record(out,[('source',[],'TimeoutError')],self.now,period=days.window(day))
        target=self.root/'reports/recovery'/f'{day}.json'
        target.parent.mkdir(parents=True)
        target.write_text(json.dumps([dict(title='Apple iPhone release', publisher='Media',
            url='https://example.org/news',published='2026-12-25T01:00:00Z')]))
        self.assertTrue(recovery.restore(self.root,self.now.replace(hour=7)))
        batch=json.loads((out/'latest.json').read_bytes())['batch']
        daily=self.root/'reports/daily'/f'{day}.md'
        daily.parent.mkdir()
        daily.write_text('**오늘 | 주요 소식 | 긴급 0건**\n### 제품 전략\n**iPhone**\n'
                         '- 사실 — 출시. [보도] [근거](https://example.org/news)\n'
                         '### 수집 현황\nGPT 보완 검색 1회\n'+batch)
        (self.root/'.github').mkdir()
        shutil.copy(newsletter.ROOT/'.github/daily-news-issue.md',self.root/'.github')
        result=newsletter.render(self.root,day,'a'*40,newsletter.WEB+'/issues/8')
        for part in result[1:]:
            self.assertIn('GPT 보완 검색 1회',part)
            self.assertIn('검색 기간 12/24 06:00 ~ 12/28 06:00 KST',part)
            self.assertIn('부분 수집',part)
        self.assertFalse(recovery.restore(self.root,self.now.replace(hour=8)))
