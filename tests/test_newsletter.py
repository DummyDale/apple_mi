import json
import hashlib
import os
import shutil
import tempfile
import unittest
import zipfile
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from src import morning, newsletter as n, send_newsletter as send

DAY = date(2026,12,14)
NOW = datetime(2026,12,14,8,0,tzinfo=n.issue.KST)


class Newsletter(unittest.TestCase):
    def test_korean_window(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertFalse(morning.due(root,NOW.replace(hour=2),'schedule'))
            self.assertFalse(morning.due(root,NOW,'schedule'))
            folder=root/'exports'/str(DAY)
            folder.mkdir(parents=True)
            self.assertTrue(morning.due(root,NOW.replace(hour=6),'schedule'))
            for hour,expected in [(2,False),(6,False)]:
                (folder/'status.json').write_text(json.dumps(dict(coverage='ok',collected=NOW.replace(hour=hour).isoformat())))
                self.assertEqual(morning.due(root,NOW.replace(hour=6),'schedule'),expected)
            (folder/'status.json').unlink()
            (root/'reports/daily').mkdir(parents=True)
            (root/'reports/daily/2026-12-14.md').touch()
            self.assertFalse(morning.due(root,NOW.replace(hour=6),'schedule'))

    def test_no_old_or_early_send(self):
        self.assertIsNone(send.choose_day('send','',NOW.replace(hour=7),'schedule'))
        self.assertIsNone(send.choose_day('send','',NOW.replace(hour=12),'schedule'))
        self.assertIsNone(send.choose_day('send','2026-12-13',NOW,'workflow_dispatch'))
        self.assertIsNone(send.choose_day('send','',NOW,'push','2026-12-13'))
        self.assertEqual(send.choose_day('send','',NOW,'push',str(DAY)),DAY)

    def fixture(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        folder = root/'exports'/str(DAY)
        folder.mkdir(parents=True)
        for sub in ('docs','reports/daily','.github'):
            (root/sub).mkdir(parents=True)
        for path in ('docs/analysis_prompt.md','.github/daily-news-issue.md'):
            shutil.copy(n.ROOT/path, root/path)
        status = dict(day=str(DAY),coverage='ok',day_records=1,collected=NOW.isoformat(),
                      window_start='2026-12-11T06:00:00+09:00',window_end='2026-12-14T06:00:00+09:00')
        (folder/'status.json').write_text(json.dumps(status))
        (folder/'news.jsonl').write_text('{"axis":"strategy","id":"id"}')
        (folder/'headlines.jsonl').write_text('{"id":"id"}')
        (folder/'review.md').write_text('review')
        entry = dict(day=str(DAY), sha256={name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in n.FILES})
        batch = hashlib.sha256(json.dumps(entry,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:16]
        (root/'exports/index.json').write_text(json.dumps(dict(days=[entry])))
        (root/'exports/latest.json').write_text(json.dumps(dict(day=str(DAY),batch=batch)))
        (root/'reports/daily/2026-12-14.md').write_text(
            '**오늘 | 출시 전망 하반기로 변경 | 긴급 0건**\n### 제품 전략\n**Mac**\n'
            '- 사실 — 하반기 전망. 수량 미확인. [보도] [근거](https://example.org/a)\n'
            '- 영향 — 판매 기간 연장 가능. [보도] [기사](https://example.org/b)\n'
            '### 수집 현황\n'+batch)
        return root

    def test_report(self):
        root=self.fixture()
        result=n.render(root,DAY,'a'*40,n.WEB+'/issues/8',n.WEB+'/archive.zip')
        for part in result:
            self.assertNotIn('미확인',part)
            self.assertNotIn('확인 필요',part)
            self.assertNotIn('기사 분석 전',part)
        for part in result[1:]:
            self.assertIn('검색 기간 12/11 06:00 ~ 12/14 06:00 KST',part)
        html=result[1]
        self.assertLess(html.index('당일 자료 ZIP'),html.index('누적 1건'))
        self.assertIn('보도',html)
        self.assertIn('하반기',html)
        self.assertNotIn('<script',html)
        with tempfile.TemporaryDirectory() as tmp:
            md,z=n.package(root,DAY,Path(tmp))
            before=z.read_bytes()
            n.package(root,DAY,Path(tmp))
            self.assertEqual(before,z.read_bytes())
            with zipfile.ZipFile(z) as bundle:
                self.assertIsNone(bundle.testzip())
                self.assertEqual(set(bundle.namelist()),set(n.FILES)|{md.name,'events.jsonl','analysis_prompt.md'})
            mail=send.message('a@example.org','b@example.org',result,md,True)
            self.assertIn('[TEST]',mail['Subject'])
            self.assertEqual(next(mail.iter_attachments()).get_payload(decode=True),md.read_bytes())
            self.assertIn(b'multipart/alternative',mail.as_bytes())

    def test_individual_cpi_release(self):
        from src.check_report import article_url
        base='https://www.bls.gov/news.release/archives/'
        self.assertTrue(article_url(base+'cpi_12102026.htm'))
        self.assertFalse(article_url(base))

    def test_editorial_focus(self):
        root=self.fixture()
        file=root/'reports/daily/2026-12-14.md'
        raw=file.read_text()
        article='### 제품 전략'
        panel=('### 부품 수요와 대응\n'
               '- 예상 영향 — 기존 모델의 DDI 수요가 이어질 전망. [보도] [근거](https://example.org/a)\n'
               '- 점검 포인트 — 초도 발주 시점과 수량을 비교. [보도] [근거](https://example.org/a)\n')
        file.write_text(raw.replace(article,panel+article))
        subject,html,plain=n.render(root,DAY,'a'*40,n.WEB+'/issues/8')
        for part in (html,plain):
            self.assertLess(part.index('당사 관점'),part.index('제품 전략'))
            self.assertLess(part.index('예상 영향'),part.index('점검 포인트'))
            self.assertEqual(part.count('초도 발주'),1)
            self.assertEqual(part.count('기존 모델의 DDI'),1)
            self.assertEqual(part.count('당사 관점'),1)
        self.assertNotIn('당사 관점',subject)
        self.assertNotIn('당사 관점',file.read_text())
        self.assertEqual(n.clean('기존 관측 재확인. 기존 모델은 3월까지 판매.'),'기존 모델은 3월까지 판매')

    def test_legacy_impact_promoted_only_once(self):
        root=self.fixture()
        for text in n.render(root,DAY,'a'*40,n.WEB+'/issues/8')[1:]:
            self.assertEqual(text.count('판매 기간 연장 가능'),1)
            self.assertLess(text.index('판매 기간 연장 가능'),text.index('제품 전략'))

    def test_ignore_unreviewed_focus(self):
        raw='- 예상 영향 — 출처 없음.\n### 수집 현황\n- 점검 포인트 — 제외 [링크](https://example.org/a)'
        self.assertFalse(n.focus_rows(raw,[]))

    def test_manual_date_inputs(self):
        for mode in ('test', 'preview'):
            for value in ('', '  ', '20261214', ' 2026-12-14 '):
                self.assertEqual(send.choose_day(mode,value,NOW,'workflow_dispatch'),DAY)
            for value in ('2026-02-30','2026-12','2026-W51-1','bad\n::error::'):
                with self.assertRaises(n.ReportDayError) as exc:
                    send.choose_day(mode,value,NOW,'workflow_dispatch')
                self.assertNotIn(value,str(exc.exception))

    def test_uncollected_date_stops_before_archive_or_smtp(self):
        root=self.fixture()
        env=dict(GITHUB_REF='refs/heads/main',GITHUB_REPOSITORY=n.REPO,MODE='test',
                 REPORT_DAY='20261224',GITHUB_EVENT_NAME='workflow_dispatch')
        with (patch.dict(os.environ,env,clear=True),patch.object(n,'ROOT',root),
              patch.object(send,'archive_files') as archive,patch.object(send,'deliver') as deliver):
            with self.assertRaisesRegex(n.ReportDayError, '2026-12-24.*2026-12-14'):
                send.run()
            archive.assert_not_called()
            deliver.assert_not_called()

    def test_missing_review_is_distinct(self):
        root=self.fixture()
        (root/'reports/daily/2026-12-14.md').unlink()
        with self.assertRaisesRegex(n.ReportDayError, '분석 일보'):
            n.snapshot(root,DAY)

    def test_snapshot_changed(self):
        root=self.fixture()
        (root/'exports'/str(DAY)/'news.jsonl').write_text('tampered')
        with self.assertRaises(ValueError):
            n.snapshot(root,DAY)

    def test_send_path(self):
        root=self.fixture()
        env=dict(GITHUB_REF='refs/heads/main',GITHUB_REPOSITORY=n.REPO,MODE='send',
                 GITHUB_EVENT_NAME='schedule',GMAIL_ADDRESS='from@example.org',
                 GMAIL_APP_PASSWORD='mock',RECIPIENT='recipient@example.org')
        body=n.issue.issue_body(root,DAY,n.REPO)
        with (patch.dict(os.environ,env,clear=True),patch.object(n,'ROOT',root),
              patch.object(send,'datetime') as clock,patch.object(send,'archive_files',return_value={}) as files,
              patch.object(send.subprocess,'check_output',return_value='a'*40),
              patch.object(send,'store_file',return_value='https://example.org/daily'),
              patch.object(n.issue,'publish',return_value=n.WEB+'/issues/8'),
              patch.object(send,'api',return_value={'body':body}),
              patch.object(send,'deliver') as deliver,patch('builtins.print')):
            clock.now.return_value=NOW
            send.run()
            deliver.assert_called_once()
            self.assertEqual(deliver.call_args.args[0]['To'],'recipient@example.org')
            files.return_value={f'delivery/{DAY}.sent':'sha'}
            send.run()
            deliver.assert_called_once()

    def test_mailbox_diagnostics_do_not_echo_input(self):
        self.assertEqual(send.address('  user+mi@example.org  '),'user+mi@example.org')
        for value in ('', 'nobody', 'one@example.org;two@example.org', '지정 <a@example.org>',
                      'user@ example.org', 'bad\n::error::bad@example.org', '"user@example.org"'):
            with self.assertRaises(send.MailboxError) as err:
                send.validate({'GMAIL_ADDRESS': value, 'APPLE_MI_TEST_RECIPIENT': 'ok@example.org'})
            diagnostic = str(err.exception)
            self.assertIn('GMAIL_ADDRESS', diagnostic)
            self.assertNotIn('APPLE_MI_TEST_RECIPIENT',diagnostic)
            self.assertNotIn('example.org',diagnostic)
            self.assertNotIn('\n',diagnostic)
            if value:
                self.assertNotIn(value,diagnostic)

    def test_test_and_production_mailbox_names(self):
        root = self.fixture()
        for mode,key in [('test','APPLE_MI_TEST_RECIPIENT'),('send','APPLE_MI_RECIPIENT')]:
            env=dict(GITHUB_REF='refs/heads/main',GITHUB_REPOSITORY=n.REPO,MODE=mode,
                     GITHUB_EVENT_NAME='workflow_dispatch',GMAIL_ADDRESS='from@example.org',
                     GMAIL_APP_PASSWORD='mock',RECIPIENT='to@example.org,another@example.org')
            with (patch.dict(os.environ,env,clear=True),patch.object(n,'ROOT',root),
                  patch.object(send,'datetime') as clock,patch.object(send,'archive_files',return_value={}),
                  patch.object(send,'deliver') as deliver,patch.object(send,'store_file') as store):
                clock.now.return_value=NOW
                with self.assertRaisesRegex(send.MailboxError,key):
                    send.run()
                deliver.assert_not_called()
                store.assert_not_called()

    def test_verification(self):
        self.assertEqual(n.clean('M7 전환 전망. 발주 미확인.'),'M7 전환 전망')
        self.assertEqual(n.clean('공급사는 A라는 보도가 있으나 사실이 아닐 수 있음.'),'')
        self.assertFalse(n.sources('[나](javascript:alert) [링크](https://a:b@example.org)'))
        with self.assertRaises(ValueError):
            send.address('a@example.org,b@example.org')

    @patch('src.send_newsletter.create')
    @patch('src.send_newsletter.smtplib.SMTP_SSL')
    def test_duplicate_claim(self,smtp,create):
        create.side_effect=RuntimeError()
        with self.assertRaises(RuntimeError):
            send.deliver(None,'a@example.org','mock',DAY,'file')
        smtp.return_value.send_message.assert_not_called()

    @patch('src.send_newsletter.create')
    @patch('src.send_newsletter.smtplib.SMTP_SSL')
    def test_submission(self,smtp,create):
        smtp.return_value.send_message.return_value={}
        send.deliver(None,'a@example.org','mock',DAY,'file',True)
        create.assert_not_called()
        send.deliver(None,'a@example.org','mock',DAY,'file')
        self.assertEqual([i.args[0] for i in create.call_args_list],
                         ['delivery/2026-12-14.claim','delivery/2026-12-14.sent'])

    @patch('src.send_newsletter.create')
    @patch('src.send_newsletter.smtplib.SMTP_SSL')
    def test_unknown_outcome(self,smtp,create):
        smtp.return_value.send_message.side_effect=TimeoutError()
        with self.assertRaises(TimeoutError):
            send.deliver(None,'a@example.org','mock',DAY,'file')
        self.assertEqual(create.call_count,1)
        self.assertEqual(smtp.return_value.send_message.call_count,1)
