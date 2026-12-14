"""Deliver a single, reviewed KST issue. SMTP acceptance is not inbox delivery."""
import base64
import hashlib
import json
import os
import re
import smtplib
import ssl
import subprocess
import sys
import tempfile
import time
from datetime import date, datetime
from email.message import EmailMessage
from email.utils import format_datetime, make_msgid
from pathlib import Path

if __package__:
    from .business_days import business_day
    from . import newsletter as news
    from .mail_addresses import MailboxError, address, validate
else:
    from business_days import business_day
    import newsletter as news
    from mail_addresses import MailboxError, address, validate

GH = 'repos/' + news.REPO
KST = news.issue.KST


def api(method, path, data=None):
    args = ['gh','api','-X',method,GH+path]
    if data is not None:
        args += ['--input','-']
    result = subprocess.run(args, input=json.dumps(data) if data is not None else None,
                            text=True, capture_output=True, timeout=45)
    if result.returncode:
        raise RuntimeError('GitHub archive operation failed')
    return json.loads(result.stdout)


def archive_files():
    tree = api('GET', '/git/trees/'+news.ARCHIVE+'?recursive=1')
    if tree['truncated']:
        raise RuntimeError('Archive listing truncated')
    return {item['path']:item['sha'] for item in tree['tree'] if item['type']=='blob'}


def create(path, content):
    # No previous SHA supplied. An existing delivery claim cannot be overwritten.
    return api('PUT','/contents/'+path,dict(branch=news.ARCHIVE,
               message='Apple MI '+path,content=base64.b64encode(content).decode('ascii')))


def store_file(path, data, files):
    digest = hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()
    if path in files:
        if files[path] != digest:
            raise RuntimeError('Archived filename already used for different content')
    else:
        if create(path,data)['content']['sha'] != digest:
            raise RuntimeError('Archive digest mismatch')
    return news.WEB+'/blob/'+news.ARCHIVE+'/'+path


def message(sender, recipient, parts, md, test=False):
    subject,html,plain = parts
    mail = EmailMessage()
    mail['From'] = 'Apple MI <'+address(sender)+'>'
    mail['To'] = address(recipient)
    mail['Subject'] = ('[TEST] ' if test else '')+subject
    mail['Date'] = format_datetime(datetime.now(KST))
    mail['Message-ID'] = make_msgid()
    mail.set_content(plain)
    mail.add_alternative(html,subtype='html')
    mail.add_attachment(md.read_bytes(),maintype='text',subtype='markdown',
                        filename=md.name,params={'charset':'utf-8'})
    return mail


def deliver(mail, sender, password, day, report_name, test=False):
    # Only retry a connection failure BEFORE SMTP submission.
    for attempt in range(2):
        try:
            smtp = smtplib.SMTP_SSL('smtp.gmail.com',465,context=ssl.create_default_context(),timeout=35)
            break
        except OSError:
            if attempt:
                raise
            time.sleep(5)
    prefix = f'delivery/{day}'
    record = json.dumps(dict(report=report_name,run=os.environ.get('GITHUB_RUN_ID'),
                             time=datetime.now(KST).isoformat())).encode()
    try:
        smtp.login(sender,password)
        if not test:
            create(prefix+'.claim',record)
        refused = smtp.send_message(mail)
        if refused:
            raise RuntimeError('SMTP refusal')
        if not test:
            create(prefix+'.sent',record)
    finally:
        smtp.close()


def choose_day(mode, requested, now, event, marker=''):
    requested = requested.strip()
    if mode == 'send':
        if requested or not 8 <= now.hour < 12 or not business_day(now.date()):
            return None
        if event == 'push' and marker.split()[:1] != [str(now.date())]:
            return None
        return now.date()
    if mode not in ('preview','test') or event != 'workflow_dispatch':
        raise ValueError('Unknown mode')
    if not requested:
        return now.date()
    if re.fullmatch(r'[0-9]{8}', requested):
        requested = f'{requested[:4]}-{requested[4:6]}-{requested[6:]}'
    if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', requested):
        try:
            return date.fromisoformat(requested)
        except ValueError:
            pass
    raise news.ReportDayError('날짜를 YYYY-MM-DD 또는 YYYYMMDD 형식으로 입력하세요. 빈칸은 한국시간 오늘입니다.')


def run():
    env = os.environ
    if env['GITHUB_REF'] != 'refs/heads/main' or env['GITHUB_REPOSITORY'] != news.REPO:
        raise ValueError('Unexpected repository or branch')
    mode = env.get('MODE') or 'send'
    event = env['GITHUB_EVENT_NAME']
    root = news.ROOT
    marker = (root/'config/mail-request.txt').read_text().strip() if event=='push' else ''
    requested = env.get('REPORT_DAY','')
    if event == 'push' and re.fullmatch(r'preview \d{4}-\d{2}-\d{2}', marker):
        mode, requested = marker.split()
        event = 'workflow_dispatch'  # this push can only render a preview
    now = datetime.now(KST)
    if event == 'push' and now.hour == 7 and now.minute >= 50:
        time.sleep((now.replace(hour=8,minute=0,second=1)-now).total_seconds())
        now = datetime.now(KST)
    day = choose_day(mode,requested,now,event,marker)
    if day is None:
        print('Outside automatic send window or request date mismatch. No mail.')
        return
    if mode == 'send':
        files = archive_files()
        if f'delivery/{day}.sent' in files:
            print('Already sent.'); return
        if f'delivery/{day}.claim' in files:
            raise RuntimeError('Indeterminate SMTP outcome. Check Sent before retrying')
    folder, report, raw, status, counts, batch = news.snapshot(root,day)
    if mode in ('test', 'send'):
        field = 'APPLE_MI_TEST_RECIPIENT' if mode == 'test' else 'APPLE_MI_RECIPIENT'
        boxes = validate({'GMAIL_ADDRESS': env.get('GMAIL_ADDRESS',''), field: env.get('RECIPIENT','')})
        sender, recipient = boxes['GMAIL_ADDRESS'], boxes[field]
        password = env.get('GMAIL_APP_PASSWORD','').replace(' ','')
        if not password:
            raise MailboxError('GMAIL_APP_PASSWORD 설정이 비어 있습니다.')
    if mode != 'send':
        files = archive_files()
    sha = subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()
    body = news.issue.issue_body(root,day,news.REPO)
    if mode == 'send':
        latest = json.loads((root/'exports/latest.json').read_bytes())
        if latest['day'] != str(day) or latest['batch'] != batch:
            raise ValueError('Current batch mismatch')
        issue_url = news.issue.publish(news.REPO,day,f'Apple MI 뉴스 | {day}',body)
        if api('GET','/issues/'+issue_url.split('/')[-1])['body'].strip() != body.strip():
            raise RuntimeError('Issue has not been updated')
    else:
        issue_url = news.WEB+'/issues?q=is%3Aissue+'+str(day)
    with tempfile.TemporaryDirectory() as work:
        md, bundle = news.package(root,day,Path(work))
        zip_url = None
        try:
            zip_url = store_file('daily/'+batch+'/'+bundle.name,bundle.read_bytes(),files)+'?raw=true'
        except (RuntimeError,subprocess.TimeoutExpired):
            print('::warning::Daily ZIP unavailable. Full archive and MD retained.')
        parts = news.render(root,day,sha,issue_url,zip_url)
        if mode=='preview':
            path = 'previews/'+report.stem+'-'+sha[:10]+'.html'
            print('HTML preview:',store_file(path,parts[1].encode(),files))
            return
        mail = message(sender,recipient,parts,md,mode=='test')
        deliver(mail,sender,password,day,report.name,mode=='test')
        print('SMTP accepted. Mode:',mode)


if __name__ == '__main__':
    try:
        run()
    except MailboxError as error:
        print(f'::error title=Apple MI 메일 설정 확인::{error} 메일은 발송하지 않았습니다.')
        sys.exit(1)
    except news.ReportDayError as error:
        print(f'::error title=Apple MI 일보 날짜 확인::{error} 메일은 발송하지 않았습니다.')
        sys.exit(1)
    except Exception as error:
        # Never echo SMTP responses, credentials or recipient addresses.
        import traceback
        where = traceback.extract_tb(error.__traceback__)[-1]
        print('::error::Newsletter stopped at '+where.name+' line '+str(where.lineno)+
              ' ('+type(error).__name__+'). Check report, delivery markers and SMTP status.')
        sys.exit(1)
