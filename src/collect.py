"""Collect public headline metadata. All labels are leads for human/AI review."""
import csv, hashlib, html, json, os, re, sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl, urljoin
from urllib.request import Request, urlopen
from urllib.error import HTTPError

if __package__:
    from .business_days import window
    from .coverage_rules import coverage as batch_coverage
    from .signals import PROMO, signals
else:
    from business_days import window
    from coverage_rules import coverage as batch_coverage
    from signals import PROMO, signals

ROOT=Path(__file__).resolve().parents[1]
KST=timezone(timedelta(hours=9))
LIMIT=5_000_000

def dump(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True)
def sha(x):
    return hashlib.sha256(x.encode()).hexdigest()
def table(path):
    with (ROOT/path).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))
def clean(s):
    return ' '.join(html.unescape(re.sub('<[^>]*>',' ',s or '')).split())[:500]
def url(s):
    try:
        p=urlsplit(s.strip())
        if p.scheme!='https' or not p.hostname or p.username or p.password or re.search(r'[\s<>\\]',s):return ''
        q=[(k,v) for k,v in parse_qsl(p.query,keep_blank_values=True)
           if not k.lower().startswith(('utm_','fbclid','gclid'))]
        return urlunsplit(('https',p.netloc.lower(),p.path,urlencode(q),''))
    except ValueError:return ''
def stamp(s,zone=timezone.utc):
    for parse in [datetime.fromisoformat,parsedate_to_datetime,lambda x:datetime.strptime(x,'%B %d, %Y')]:
        try:
            dt=parse(s)
            return (dt if dt.tzinfo else dt.replace(tzinfo=zone)).astimezone(KST).isoformat(timespec='seconds')
        except (TypeError,ValueError,OverflowError,IndexError):pass
    return ''
def parse_feed(name,raw,base):
    if name=='Sony Semiconductor':
        pat=r'<a href="(/en/news/\d{4}/\d+\.html)"[^>]*><div class="date">(.*?)</div>.*?<p class="title[^"]*">(.*?)</p>'
        for link,day,title in re.findall(pat,raw.decode(),re.S):
            yield clean(title),urljoin(base,link),stamp(day,KST),name,''
        return
    if re.search(br'<!ENTITY|<!DOCTYPE',raw,re.I):raise ValueError('DTD')
    root=ET.fromstring(raw)
    for e in root.iter():e.tag=e.tag.split('}')[-1]
    for i in root.iter():
        if i.tag not in ('entry','item'):continue
        link=next((a.get('href') or a.text or '' for a in i.findall('link')
                   if a.get('rel','alternate')=='alternate'),'')
        title=clean(i.findtext('title'))
        day=next((i.findtext(k) for k in ('published','pubDate','date','updated') if i.findtext(k)),'')
        # Feed descriptions are used in memory for matching only.
        info=clean(i.findtext('description') or i.findtext('summary') or i.findtext('content'))
        source = i.find('source')
        source_url = source.get('url', '') if source is not None else ''
        yield title,link,stamp(day,KST if name=='The Elec' else timezone.utc),clean(i.findtext('source')) or name,info,source_url

def origin_fields(link, source):
    host = urlsplit(link).hostname
    if host == 'news.google.com':
        # Relay paths are excluded by the publisher's robots policy.
        # Publisher homepages may use HTTP; only their host is retained.
        checked = url(source.replace('http://', 'https://', 1) if source.startswith('http://') else source)
        publisher = urlsplit(checked)
        domain = publisher.hostname if publisher.username is None else None
        return dict(domain=domain or '', origin_url='')
    path = urlsplit(link).path.strip('/')
    listing = not path or re.fullmatch(r'(?:.*/)?archives?(?:/\d{4})?(?:/\d{1,2})?', path, re.I)
    return dict(domain=host, origin_url='' if listing or urlsplit(link).username is not None else link)


def pattern(words):
    return re.compile('|'.join(r'(?<![a-z0-9])'+re.escape(w)+r'(?![a-z0-9])' if w.isascii()
                               else re.escape(w) for w in sorted(set(words),key=len,reverse=True) if w),re.I)
class Matcher:
    def __init__(self):
        self.by_region=defaultdict(set)
        names=set()
        for row in table('reference/suppliers.csv')+table('reference/updates.csv'):
            names.add(row['supplier'])
            self.by_region[row['region']].add(row['supplier'])
        self.terms={n:[n] for n in sorted(names)}
        for n in self.terms:
            short=re.split(r' (?:Incorporated|Corporation|Holdings|Company|Co\.|Limited|Inc\.)',n)[0]
            if len(short)>=5 and short not in ('Sharp','Career','Delta','Flex','Pioneer','Catch','Intel'):
                self.terms[n].append(short)
        for row in table('config/aliases.csv'):
            key=next((n for n in sorted(names) if n.startswith(row['prefix'])),row['prefix'])
            self.terms.setdefault(key,[]).extend(row['aliases'].split('|'))
        regions={k:[k] for k in self.by_region}
        for row in table('config/regions.csv'):
            regions.setdefault(row['region'],[row['region']]).extend(row['aliases'].split('|'))
        self.facilities = {
            row['site_id']: pattern(row['aliases'].split('|'))
            for row in table('reference/facilities.csv')
            if row['aliases']
        }
        self.sites={k:pattern(v) for k,v in regions.items()}
        self.companies={k:pattern(v) for k,v in self.terms.items()}
    def match(self,s):
        return sorted(k for k,p in self.companies.items() if p.search(s)),sorted(k for k,p in self.sites.items() if p.search(s))

TOPICS={
 'iPhone':r'iphone|아이폰|蘋果手機|苹果手机',
 'Mac':r'macbook|\bmac(s|os)?\b|imac|맥북|맥미니',
 'iPad':r'ipad|아이패드',
 '제품·서비스':r'apple intelligence|siri|icloud|applecare|ios\b|trade.in|subscription',
 '가격·판촉':r'price|discount|promotion|할인|가격|降价|促銷',
 '판매·생산':r'shipment|sales|sell.through|demand|inventory|orders?|production|build plan|출하|판매|발주|감산|재고|訂單|销量|减产',
 '공급차질':r'resum(e|ed|ption)|outage|halt|suspend|disrupt|shutdown|earthquake|flood|factory fire|recall|shortage|정전|지진|가동 중단|재가동|생산재개|파업|停電|停工|地震|操業停止|mất điện',
 '투자·조달':r'invest|capacity|joint venture|supplier|foundry|fab\b|증설|투자|양산|공급|擴產|増設',
 'PC·태블릿':r'\bpc[s]?\b|laptop|notebook|tablet|copilot\+|태블릿|노트북',
 'IB·조사기관':r'j\.?p\.? ?morgan|morgan stanley|counterpoint|omdia|\bidc\b|goldman sachs|barclays|\bubs\b'
}
def classify(name,title,info,m):
    s=title+' '+info
    firms,areas=m.match(s)
    facilities = sorted(key for key, pattern in m.facilities.items() if pattern.search(s))
    tags=[k for k,p in TOPICS.items() if re.search(p,s,re.I)]
    core=bool(re.search(r'apple\b|애플|蘋果|苹果|アイフォン',s,re.I) or set(tags)&{'iPhone','Mac','iPad'})
    labels = signals(title, info, official=name == 'Apple US')
    if name in ('Search/Japan', 'Search/Japan JV', 'Search/US Facilities'):
        if not (core or labels['product'] != ['other'] or 'アップル' in s):
            return
    if not (core or 'アップル' in s or 'services' in labels['product'] or firms or facilities or 'PC·태블릿' in tags or (areas and '공급차질' in tags)
            or name in ('Sony Semiconductor','Apple US')):return
    risk='공급차질' in tags and bool(core or firms or areas or facilities)
    score=3 if risk else 2 if (set(tags)&{'판매·생산','투자·조달','IB·조사기관'}) else 1
    if 'services' in labels['product'] and PROMO.search(title):
        score = 1
    return dict(**labels, companies=firms,regions=areas,facilities=facilities,tags=tags,review=score)
def feed_window(day):
    # The supplementary feed snapshot closes before the 05:37 KST job.
    return tuple(dt - timedelta(minutes=30) for dt in window(day))


def sources(day=None, *, requested_at=None):
    day = day or datetime.now(KST).date()
    start, end = feed_window(day)
    # Relative RSS lookback is measured at request time. Allow for runner lag,
    # then enforce the exact half-open interval locally.
    lag = max(0, int((requested_at - end).total_seconds() // 3600)) if requested_at else 0
    hours = (end - start).days * 24 + lag + 1
    cfg=json.loads((ROOT/'config/sources.json').read_text())
    feeds=cfg['feeds'].copy()
    for name,(lang,country,query) in cfg['search'].items():
        expires = cfg.get('search_expires', {}).get(name)
        if expires and day.isoformat() > expires:
            continue
        feeds['Search/'+name]='https://news.google.com/rss/search?'+urlencode(
         dict(q=query+f' when:{hours}h',hl=lang,gl=country,ceid=country+':'+lang.split('-')[0]))
    return feeds
def fetch(pair):
    name,base=pair
    try:
        req=Request(base,headers={'User-Agent':'PublicNewsMonitor/1.0 (RSS reader)','Accept':'*/*'})
        with urlopen(req,timeout=18) as f:
            if urlsplit(f.url).scheme!='https':raise ValueError('redirect')
            raw=f.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError('too large')
        rows=list(parse_feed(name,raw,base))
        if not rows or not any(t and url(l) for t,l,*_ in rows):raise ValueError('empty or invalid feed')
        return name,rows,None
    except Exception as e:
        err='HTTP '+str(e.code) if isinstance(e,HTTPError) else type(e).__name__
    return name,[],err

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(data,encoding='utf-8')
def rows(path):
    if path.exists():
        with path.open(encoding='utf-8') as f:
            for line in f:
                if line.strip():yield json.loads(line)

def record(out,results,now,*,period=None):
    m=Matcher()
    if period is not None:
        start, end = period
    day=now.date().isoformat()
    run=now.isoformat(timespec='seconds')
    folder=out/day
    prior_status = folder/'status.json'
    if prior_status.is_file():
        previous = datetime.fromisoformat(json.loads(prior_status.read_bytes())['collected'])
        if datetime.fromisoformat(run) <= previous:
            advanced = previous + timedelta(microseconds=1)
            if advanced.date() != now.date():
                raise ValueError('No later timestamp available for collection day')
            run = advanced.isoformat()
    history={}; seen=set(); index=[]
    for f in sorted(out.glob('????-??-??/news.jsonl')):
        for a in rows(f):
            history[a['id']]=a
            seen.add((a['id'],a['version']))
    today=list(rows(folder/'news.jsonl'))
    stats={}; added=0
    origin_resolved = 0
    for name,items,err in results:
        latest=max((i[2] for i in items if i[2]<=run),default='')
        state='error' if err else 'undated' if not latest else 'ok'
        if latest and not err and name!='Sony Semiconductor' and (now-datetime.fromisoformat(latest)).days>7:state='stale'
        stat=stats[name]=dict(status=state,error=err,entries=len(items),saturated=len(items)>=100,latest=latest,added=0,rejected=0)
        for title,link,date,publisher,info,*source in items:
            link=url(link)
            if not title or not link or date>run:
                stat['rejected']+=1
                continue
            if period is not None:
                if not date or not start <= datetime.fromisoformat(date) < end:
                    reason = 'undated' if not date else 'outside_window'
                    stat[reason] = stat.get(reason, 0) + 1
                    continue
            elif date and (now-datetime.fromisoformat(date)).days>30:continue
            tags=classify(name,title,info,m)
            if not tags:continue
            key=sha(link)[:20]
            version=sha(dump([title,date,publisher]))[:16]
            if (key,version) in seen:continue
            origin = origin_fields(link, source[0] if source else '')
            origin_resolved += bool(origin['origin_url'])
            a=dict(**origin, id=key,version=version,previous=history.get(key,{}).get('version'),observed=run,
                   feed_date=date or None,feed=name,publisher=publisher,title=title,url=link,**tags)
            today.append(a);history[key]=a;seen.add((key,version))
            stat['added']+=1;added+=1
    # Chronological append order preserves corrections. Search links can repeat the same original claim.
    write(folder/'news.jsonl',''.join(dump(a)+'\n' for a in today))
    coverage = batch_coverage(stats)
    info=dict(schema=1,day=day,collected=run,coverage=coverage,new_this_run=added,
              day_records=len(today),sources=stats,origin_resolved=origin_resolved,origin_failed=added-origin_resolved)
    if period is not None:
        info.update(window_start=start.isoformat(), window_end=end.isoformat())
    write(folder/'status.json',json.dumps(info,ensure_ascii=False,indent=2)+'\n')
    # One headline per publisher/date in the reading list for repeated titles.
    unique={}; latest_ids={a['id']:a for a in today}
    for a in latest_ids.values():
        key=(a['publisher'].casefold(),a['title'].casefold(),(a['feed_date'] or '')[:10])
        unique.setdefault(key,a)
    def rank(a):
        focused=bool(set(a['tags'])&{'iPhone','Mac','iPad'} or re.search('apple|애플|蘋果|苹果',a['title'],re.I))
        recent=bool(a['feed_date'] and a['feed_date']>=(now-timedelta(days=2)).isoformat())
        axis = a.get('axis')
        if axis is None:
            axis = signals(a['title'], '')['axis']
        priority = {'strategy': 3, 'market': 2, 'vendor': 1, 'other': 0}
        return (recent, priority[axis], focused, a['review'], a['feed_date'] or '')
    ordered=sorted(unique.values(),key=rank,reverse=True)
    compact=[dict(id=a['id'],title=a['title'],source=a['publisher'],date=a['feed_date'],tags=a['tags'],review=a['review']) for a in ordered]
    write(folder/'headlines.jsonl',''.join(dump(a)+'\n' for a in compact))
    lines=['# 공개 기사 검토 목록 · '+day,'',f'수집 {run} / 상태 {coverage} / 당일 누적 {len(today)}건',
           '','자동 분류한 검토 순서다. 원문, 사건 발생일, 실제 공급 관계는 별도 확인한다. 검색 재인용과 정정 전 기록이 포함될 수 있다.','']
    lines.append(f'상위 40건 표시 · 전체 제목 {len(ordered)}건은 [headlines.jsonl](headlines.jsonl), 원본 링크와 정정 이력은 [news.jsonl](news.jsonl) 참조.\n')
    for a in ordered[:40]:
        title=html.escape(a['title']).replace('[','(').replace(']',')').replace('!','')
        lines.append('- '+a['id']+' · '+(a['feed_date'] or '날짜 미상')[:10]+' · '+re.sub(r'[^\w .가-힣-]','',a['publisher'])+' · '+','.join(a['tags'])+' · ['+title+'](<'+a['url']+'>)')
    write(folder/'review.md','\n'.join(lines)+'\n')
    for f in sorted(out.glob('????-??-??/news.jsonl')):
        files={x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in f.parent.iterdir() if x.name in ('news.jsonl','status.json','review.md','headlines.jsonl')}
        index.append(dict(day=f.parent.name,sha256=files))
    write(out/'index.json',json.dumps(dict(schema=1,latest=day,days=index),indent=2)+'\n')
    write(out/'latest.json',dump(dict(day=day,collected=run,coverage=coverage,records=len(today),batch=sha(dump(index[-1]))[:16]))+'\n')
    return info

if __name__=='__main__':
    if __package__:
        from .morning import due
    else:
        from morning import due
    now = datetime.now(KST)
    if not due(ROOT, now, os.environ.get('GITHUB_EVENT_NAME', 'workflow_dispatch')):
        sys.exit('No new collection due.')
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(fetch,sources(now.date(), requested_at=now).items()))
    report=record(ROOT/'exports',results,datetime.now(KST),period=feed_window(now.date()))
    print(json.dumps(report,ensure_ascii=False,indent=2))
