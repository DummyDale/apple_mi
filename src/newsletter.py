"""Offline Apple MI mail renderer. Only the reviewed Markdown is editorial input."""
import hashlib
import json
import re
import zipfile
from collections import Counter
from datetime import date, datetime
from html import escape as h
from pathlib import Path
from urllib.parse import urlsplit

if __package__:
    from . import daily_issue as issue
else:
    import daily_issue as issue

ROOT = issue.ROOT
REPO = 'DummyDale/apple_mi'
WEB = 'https://github.com/' + REPO
ARCHIVE = 'mail-archive'
LINK = re.compile(r'\[([^\]\n]+)\]\(<?(https://[^\s<>()]+)>?\)')
GRADE = re.compile(r'\[(공식|보도|리포트|루머|추정|전망)\]')
NOISE = re.compile(r'기존 관측 재확인|미확인|확인되지|확인 안|불확실한 정보|확인할 수 없|사실이 아닐|팩트가 아닐|확인 필요|미검토|미열람|추가 확인|근거 부족|수치표 제외|새 소식 없음|근거 미공개|추가 검증 필요|사실 여부|수집 (?:기사|건수|현황)|(?:기사|수집|검토|기타)\s*\d+건')
FILES = ('news.jsonl', 'headlines.jsonl', 'review.md', 'status.json')


class ReportDayError(ValueError):
    """Safe, user-facing diagnostics using only parsed dates and fixed text."""


def snapshot(root, day):
    folder = root/'exports'/str(day)
    index = json.loads((root/'exports/index.json').read_bytes())
    entry = next((i for i in index['days'] if i['day'] == str(day)), None)
    if entry is None:
        latest = max((date.fromisoformat(i['day']) for i in index['days']), default=None)
        hint = f'최근 수집일은 {latest}입니다.' if latest else '수집된 날짜가 없습니다.'
        raise ReportDayError(f'{day} 수집 자료가 없습니다. {hint} '
                             'Run workflow에서 날짜를 확인하세요. 빈칸은 한국시간 오늘입니다.')
    status = json.loads((folder/'status.json').read_bytes())
    batch = hashlib.sha256(json.dumps(entry, sort_keys=True, ensure_ascii=False,
                                      separators=(',', ':')).encode()).hexdigest()[:16]
    if (status['day'] != str(day) or status['coverage'] not in ('ok', 'partial')
            or datetime.fromisoformat(status['collected']).astimezone(issue.KST).date() != day):
        raise ValueError('Invalid collection day or failed coverage')
    for name in FILES:
        if hashlib.sha256((folder/name).read_bytes()).hexdigest() != entry['sha256'][name]:
            raise ValueError('Invalid file digest ' + name)
    records = issue.read_jsonl(folder/'news.jsonl')
    if len(records) != status['day_records']:
        raise ValueError('Record count mismatch')
    report = issue.latest_report(root, day)
    if not report or not report.is_file():
        raise ReportDayError(f'{day} 자료는 수집됐지만 분석 일보가 아직 없습니다. 일보 작성 후 실행하세요.')
    raw = report.read_text(encoding='utf-8')
    if batch not in raw or '기사 분석 전' in raw:
        raise ReportDayError(f'{day} 일보가 최신 수집본과 일치하지 않거나 분석 전입니다. 검토 후 실행하세요.')
    return folder, report, raw, status, Counter(i.get('axis','other') for i in records), batch


def package(root, day, out):
    folder, report, raw, *_ = snapshot(root, day)
    out.mkdir(parents=True, exist_ok=True)
    stem = 'Apple_MI_' + report.stem.replace('-', '', 2)
    md = out/(stem + '.md')
    md.write_bytes(report.read_bytes())
    bundle = out/(stem + '.zip')
    with zipfile.ZipFile(bundle, 'w', zipfile.ZIP_DEFLATED) as z:
        for file in [md, root/'docs/analysis_prompt.md', *(folder/name for name in FILES)]:
            z.writestr(zipfile.ZipInfo(file.name), file.read_bytes(), zipfile.ZIP_DEFLATED)
        events = root/'reports/events'
        versions = [events/f'{day}.jsonl', *sorted(events.glob(f'{day}-v*.jsonl'))]
        z.writestr(zipfile.ZipInfo('events.jsonl'), ''.join(f.read_text().strip()+'\n' for f in versions if f.exists()), zipfile.ZIP_DEFLATED)
    return md, bundle


def clean(line):
    # Drop whole sentences containing editorial caveats, never strip their negation alone.
    line = GRADE.sub('', LINK.sub('', line)).replace('**','').replace('`','')
    line = re.sub(r'\([a-f0-9]{16,64}\)', '', line)
    line = re.sub(r'^(?:[-*+]\s+|#+\s+)', '', line.strip())
    line = re.sub(r'^(?:사실|영향|확인|대응)\s*[—–-]\s*', '', line)
    line = re.sub(r'\s*[·.\s]+$', '', line)
    return ' '.join(s.strip(' ·') for s in re.split(r'(?<=[.!?])\s+', line)
                    if s.strip(' ·') and not NOISE.search(s)).strip(' ·.')


def sources(line):
    links = []
    for label, url in LINK.findall(line):
        try:
            parsed = urlsplit(url)
            if not parsed.hostname or parsed.username or parsed.password or '\\' in url:
                continue
        except ValueError:
            continue
        if url not in [s[1] for s in links]:
            links.append((label.strip(), url))
    return links


FOCUS = re.compile(r'^[-*+]\s+\*{0,2}(예상 영향|점검 포인트|대응 제안)\*{0,2}\s*[—–-]\s*(.+)')


def focus_rows(raw, entries):
    """Use the author's analysis in both email formats, never infer a supply award."""
    rows = {}
    for line in issue.REVIEW_NOTES.split(raw, maxsplit=1)[0].splitlines():
        match = FOCUS.match(line.strip())
        if match:
            label, content = match.groups()
            text, links = clean(content), sources(content)
            if text and links:
                rows.setdefault(label, (text, links))
    if not rows:
        # Older editions have only per-story analysis. Promote it once.
        for entry in entries:
            if entry['impact']:
                rows['예상 영향'] = (entry['impact'], entry['links'])
                break
    return rows


def items(raw):
    main = issue.REVIEW_NOTES.split(raw, maxsplit=1)[0].strip()
    blocks, current, section = [], None, '주요 변화'
    for original in main.splitlines()[1:]:
        line = original.strip()
        if not line:
            continue
        if line.startswith('#'):
            section = re.sub(r'^#+\s*[①②③④⑤]?\s*','',line)
            current = None
            continue
        if line.startswith('|'):
            cells = [s.strip() for s in line.strip('|').split('|')]
            if not sources(line) or len(cells)<5:
                continue
            title = ' · '.join(cells[1:4]) if len(cells)==6 else ' · '.join(cells[:3])
            value = clean(cells[-2]).replace('직전 발표값 미제시 → ','')
            if len(cells)==5 and cells[2].endswith('%') and '%' not in value:
                value = value.replace(' → ', '% → ') + '%'
                title = title.rstrip(' %')
            if value and not NOISE.search(title):
                blocks.append(dict(section=section,title=title,fact=value,impact='',
                                   grade=GRADE.findall(line),links=sources(line),number=True))
            current = None
            continue
        if line.startswith('**') and line.endswith('**') and not LINK.search(line):
            current = dict(section=section,title=clean(line),fact='',impact='',links=[],grade=[])
            blocks.append(current)
            continue
        if FOCUS.match(line):
            continue
        if not line.startswith(('- ','* ','+ ')):
            continue
        if re.match(r'^. (?:확인|참고|대응|기타|추적)\s*[—–-]',line):
            continue
        dual = re.match(r'^. (사실|영향)\s*[—–-]', line)
        if not dual:
            match = re.match(r'^. \*\*(.+?)\*\*\s*[—–-]?\s*(.*)', line)
            title, line = (clean(match[1]),match[2]) if match else ('',line)
            current = dict(section=section,title=title,fact='',impact='',links=[],grade=[])
            blocks.append(current)
        body = clean(line)
        if not current or not body:
            continue
        key = 'impact' if dual and dual[1]=='영향' else 'fact'
        current[key] = body
        current['grade'] += GRADE.findall(line)
        current['links'] += sources(line)
    return [b for b in blocks if b['fact'] and b['links'] and not NOISE.search(b['section'])]


def anchor(label, url, color='#1459a5'):
    return f'<a style="color:{color};text-decoration:underline" href="{h(url,quote=True)}">{h(label)}</a>'


def row(content, style=''):
    return f'<tr><td class="pad" style="padding:0 34px;{style}">{content}</td></tr>'


def render(root, day, sha, issue_url, zip_url=None):
    _,report,raw,status,counts,batch = snapshot(root,day)
    entries = items(raw)
    lead = raw.splitlines()[0].strip('*# ')
    if '|' in lead:
        lead = lead.split('|')[1]
    lead = re.sub(r'^(오늘의 한 줄|오늘의 판단)\s*[—–-]\s*','',lead.strip())
    lead = re.split(r'\s*(?:긴급|중요)\s*\d+건',lead)[0].strip(' .·')
    if NOISE.search(lead) or not lead:
        lead = next((b['title'] for b in entries if b['title']), '주요 전망 유지')
    if not entries and not re.search('특이사항 없음|변화 없음|변동 없음|주요 전망 유지',raw):
        raise ValueError('No sourced mail content')
    urgent = bool(re.search(r'긴급\s*[1-9]\d*건|\[긴급\]',raw.split('### 수집')[0]))
    subject = ('[Apple MI · 긴급]' if urgent else '[Apple MI]')+f' {day:%m/%d} | '+lead[:85]
    md_url = f'{WEB}/blob/{sha}/reports/daily/{report.name}'
    buttons = [('분석 일보 MD',md_url)]
    if zip_url:
        buttons.append(('당일 자료 ZIP',zip_url))
    buttons += [('전체 누적 ZIP',f'{WEB}/archive/{sha}.zip'),('GitHub 이슈',issue_url)]
    lines = [subject,'']
    date_label = f'{day:%Y.%m.%d}  '+('월화수목금토일'[day.weekday()])+'요일'
    body = row(f'<table width="100%" style="width:100%" role="presentation"><tr><td style="font-size:23px;font-weight:bold;color:#fff">Apple MI</td><td align="right" style="text-align:right;color:#c5d9fb;font-size:14px">{date_label}</td></tr></table>',
               'background:#10294b;padding-top:21px;padding-bottom:21px;border-top:4px solid #307de5')
    body += row('<div style="color:#1b61bc;font-size:13px;font-weight:bold;margin-bottom:10px">'+('긴급 · ' if urgent else '')+'오늘의 핵심</div>'
                +f'<div style="font-size:24px;line-height:1.47;font-weight:bold;color:#10294b;letter-spacing:-0.6px">{h(lead)}</div>',
                'background:#eff5fe;padding-top:23px;padding-bottom:25px')
    focus = focus_rows(raw, entries)
    if focus:
        lines += ['', '당사 관점']
        panel = '<div style="font-size:14px;font-weight:bold;color:#085d60">당사 관점</div>'
        references = {}
        for label, (text, links) in focus.items():
            lines.append(label+' — '+text)
            panel += ('<div style="margin-top:9px;color:#17374a;line-height:1.65">'
                      f'<strong style="color:#085d60">{h(label)}</strong> &nbsp;{h(text)}</div>')
            for name, url in links:
                references.setdefault(url, name)
        refs = list(references.items())[:3]
        panel += '<div style="margin-top:10px;font-size:12px">관련 보도·자료 &nbsp; ' + ' · '.join(
            anchor(name, url, '#12666c') for url, name in refs) + '</div>'
        lines += [name+' '+url for url,name in refs]
        body += row(panel, 'background:#eaf6f4;border-top:1px solid #c5e4df;padding-top:17px;padding-bottom:19px')
    promoted = {text for text, links in focus.values()}
    section = None
    count = 0
    for item in entries:
        if item['section'] != section:
            section = item['section']
            count += 1
            lines += ['',section]
            body += row(f'<div style="border-bottom:2px solid #19385d;padding-bottom:10px;color:#10294b;font-size:19px;font-weight:700"><span style="color:#2165ca;font-size:14px">{count:02}</span> &nbsp;{h(section)}</div>','padding-top:27px')
        grade = next(iter(item['grade']),'')
        label = (f'<span style="font-size:12px;white-space:nowrap;background:#ecf3fd;color:#1858a9;padding:3px 6px">{h(grade)}</span> &nbsp;' if grade else '')
        heading = item['title']
        fact = item['fact']
        if item.get('number'):
            heading,fact = fact,heading
        card = f'<div style="font-size:17px;font-weight:bold;color:#142e50;line-height:1.55">{label}{h(heading or fact)}</div>'
        lines += [f'[{grade}] '+(heading or fact)]
        if heading:
            card += f'<div style="margin-top:7px;color:#293e58">{h(fact)}</div>'
            lines.append(fact)
        if item['impact'] and item['impact'] != fact and item['impact'] not in promoted:
            card += '<div style="margin:9px 0 0;border-left:3px solid #4986d6;padding-left:11px;color:#154a89">'+h(item['impact'])+'</div>'
            lines.append(item['impact'])
        links = dict((url,name) for name,url in item['links'])
        visible = list(links.items())[:4]
        card += '<div style="font-size:12px;line-height:1.9;margin-top:10px">'+' &nbsp;·&nbsp; '.join(anchor(name,url) for url,name in visible)+'</div>'
        lines += [name+' '+url for url,name in visible]
        body += row('<div style="padding:17px 0;border-bottom:1px solid #dee6ef">'+card+'</div>')
    controls = ''
    for label,url in buttons:
        controls += f'<a href="{h(url)}" style="display:inline-block;margin:4px 5px 4px 0;padding:9px 12px;background:#154f98;border-radius:4px;color:#fff;text-decoration:none;font-size:13px;font-weight:bold">{label}</a>'
    body += row('<b style="color:#10294b">오늘의 자료</b><div style="margin:10px 0">'+controls+'</div><div style="color:#566c85;font-size:12px">비공개 저장소 · GitHub 로그인 필요</div>', 'padding-top:20px;padding-bottom:22px')
    time = datetime.fromisoformat(status['collected']).astimezone(issue.KST)
    footer = f"수집 {time:%H:%M} KST · {issue.COVERAGE[status['coverage']]} · 누적 {status['day_records']}건"
    if status.get('window_start') and status.get('window_end'):
        start, end = (datetime.fromisoformat(status[k]).astimezone(issue.KST)
                      for k in ('window_start','window_end'))
        footer += f' · 검색 기간 {start:%m/%d %H:%M} ~ {end:%m/%d %H:%M} KST'
    if 'GPT 보완 검색 1회' in raw or 'GPT recovery' in status.get('sources', {}):
        footer += ' · GPT 보완 검색 1회'
    split = '　'.join(f'{v} {counts[k]}건' for k,v in [('strategy','전략'),('market','시장'),('vendor','공급망'),('other','기타')])
    body += row(f'{footer}<br>{split}', 'background:#edf2f8;color:#50667e;font-size:12px;line-height:1.9;padding-top:15px;padding-bottom:15px')
    lines += ['']+[name+' '+url for name,url in buttons]+['',footer,split]
    html = ('<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            '<title>'+h(subject)+'</title><style>@media(max-width:540px){td.pad{padding-left:18px!important;padding-right:18px!important}}</style></head>'
            '<body style="margin:0;background:#e6ecf3"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr><td align="center">'
            '<!--[if mso]><table role="presentation" width="680"><tr><td><![endif]-->'
            '<table role="presentation" lang="ko" width="100%" cellpadding="0" cellspacing="0" style="width:100%;max-width:680px;margin:0 auto;background:#fff;font:15px/1.7 Malgun Gothic,Apple SD Gothic Neo,Noto Sans CJK KR,sans-serif;word-break:keep-all;overflow-wrap:anywhere;text-align:left">'
            +body+'</table><!--[if mso]></td></tr></table><![endif]--></td></tr></table></body></html>')
    return subject,html,'\n'.join(lines)
