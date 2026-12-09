"""Collect public headline metadata. All labels are leads for human/AI review."""
import csv, hashlib, html, json, re, sys, time
import xml.etree.ElementTree as ET
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.parse import urlencode, urlsplit, urlunsplit, parse_qsl, urljoin
from urllib.request import Request, urlopen
from urllib.error import HTTPError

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
        source=i.find('source')
        origin=host(source.get('url','')) if source is not None else ''
        yield (title,link,stamp(day,KST if name=='The Elec' else timezone.utc),
               clean(i.findtext('source')) or name,info,origin)

def host(link):
    try:
        parts=urlsplit(link)
        if parts.scheme in ('http','https') and parts.hostname and not parts.username:
            return parts.hostname.lower().rstrip('.')
    except ValueError:
        pass
    return ''

def is_address(value):
    return bool(re.search(r'^https?://|[.](?:jpe?g|png|webp|gif)$',value,re.I))

def publication(name,raw,link,origin,aliases):
    search=name.startswith('Search/') or host(link)=='news.google.com'
    domain=(origin or '') if search else host(link)
    value=raw.strip()
    if is_address(value) or not value or value.startswith('Search/'):
        home=host(value) and urlsplit(value).path in ('','/')
        value=host(value) if home else (domain or host(link)) if search else name
        if home and not domain:
            domain=value
    if is_address(value):
        value=domain or host(link)
    return aliases.get(value.casefold(),value),domain


def pattern(words):
    return re.compile('|'.join(r'(?<![a-z0-9])'+re.escape(w)+r'(?![a-z0-9])' if w.isascii()
                               else re.escape(w) for w in sorted(set(words),key=len,reverse=True) if w),re.I)
class Matcher:
    def __init__(self):
        self.by_region=defaultdict(set)
        self.core=set()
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
            self.core.add(key)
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
RESTORE=r'resum(?:e[ds]?|ing|ption)|restart|재가동|생산\s*재개|복구|復工'
TOPICS['공급차질']=RESTORE+'|'+TOPICS['공급차질']+r'|셧다운|생산\s*중단|공장\s*중단|리콜|停产|停電'
TOPICS['IB·조사기관']+=r'|\bkuo\b|郭明錤|jeff pu|gurman|canalys|gartner|trendforce|digitimes research|cinno|\bcirp\b'
TOPICS.update({
 '메모리·부품가격':r'^(?=.*(?:dram|nand|hbm|lpddr|memory|메모리|メモリ|記憶體|存储|存儲))(?=.*(?:price|cost|shortage|supply|가격|부족|공급|価格|不足|供給|價格|价格|供应|供應|短缺))',
 '관세·규제':r'tariff|section\s*232|export controls?|antitrust|\bdma\b|lawsuit|\bsues\b|관세|소송|수출규제|關稅|关税|関税',
 '실적·가이던스':r'earnings|guidance|10-Q|quarterly results|revenue|실적|매출|가이던스|财报|財報|營收',
 '소비자·품질':r'complaint|defect|\bissues?\b|problem|repair|crack|flicker|overheat|battery drain|recall|\breviews?\b|불만|결함|수리|발열|깨짐|깜박|깜빡|리콜|후기|投诉|故障|发热|维修|召回|评测',
 '출시·단종':r'launch|unveil|announc|release date|pre[ -]?order|discontinu|end of sales?|phas(?:e[ds]?|ing)[ -]out|\bexits?\b|출시|공개|단종|판매\s*중단|철수|发布|停产|停售|発売',
 '서비스·콘텐츠':r'apple\s*tv|\bmusic\b|\barcade\b|\bpodcasts?\b|app store awards?|fitness\+|\bf1\b|formula 1|\(red\)',
})
AMBIGUOUS=pattern(['Phoenix','Austin','Peoria','피오리아','Harrodsburg','해로즈버그'])
PRODUCT=re.compile(
    r'(?<![a-z0-9])(?:(iphone|아이폰|アイフォン)\s*(\d{1,2}e?)?\s*(pro\s*max|pro|air|duo|fold|plus|mini|프로\s*맥스|프로|듀오|폴드|에어)?'
    r'|(macbook|맥북|ipad|아이패드)\s*(air|pro|mini|에어|프로|미니)?'
    r'|(imac|아이맥|mac\s*mini|맥\s*미니|mac\s*studio|맥\s*스튜디오)'
    r'|((?:M[1-9]|A[12]\d))(?!\.\d)\s*(pro|max|ultra|bionic)?)(?![a-z0-9])',re.I)
LABELS=dict(zip('iphone 아이폰 アイフォン macbook 맥북 ipad 아이패드 imac 아이맥 macmini 맥미니 macstudio 맥스튜디오 프로맥스 프로 듀오 폴드 에어 미니 promax'.split(),
                ['iPhone']*3+['MacBook']*2+['iPad']*2+['iMac']*2+['Mac mini']*2+['Mac Studio']*2+
                ['Pro Max','Pro','Duo','Fold','Air','mini','Pro Max']))

def products(text):
    result=[]
    for hit in PRODUCT.finditer(text):
        parts=[re.sub(r'\s+','',v).lower() for v in hit.groups() if v]
        if (re.fullmatch(r'm\d',parts[0]) and re.search(r'地震|震度|magnitude|earthquake',text,re.I)
                and not re.search(r'apple|macbook|ipad|chip|チップ',text,re.I)):
            continue
        label=' '.join(LABELS.get(v,v if v=='mini' else v.capitalize()) for v in parts)
        if label not in result:
            result.append(label)
    return result

VALUE=r'[$€£¥₩]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:조|억|만|천|million|billion|bn|[kmb](?![a-z])))?'
NUMBER=re.compile(r'(?<![a-z0-9])[-+]?'+VALUE+r'(?:\s*[~～–-]\s*'+VALUE+r')?(?:\s*(?:%p?|대|곳|개|원|달러|엔|위안|units|GB|TB|nm|台|円|%))?',re.I)

def topic_tags(text):
    return [k for k,p in TOPICS.items() if re.search(p,text,re.I)]

def event_key(article):
    title=article['title']
    tags=topic_tags(title)
    category=next((t for t in ('공급차질','소비자·품질','실적·가이던스','관세·규제',
                              '메모리·부품가격','출시·단종','판매·생산','투자·조달','가격·판촉')
                   if t in tags),'')
    if category=='공급차질':
        category+='-복구' if re.search(RESTORE,title,re.I) else '-차질'
    named=[r.partition(':')[2] for r in article.get('review_reason',[]) if r.startswith('company:')]
    candidates=products(title)+named+article.get('facilities',[])+article['companies']+article.get('products',[])
    day=(article['feed_date'] or article['observed'])[:10]
    # Without an actor or a specific topic, preserve separate headlines.
    if not candidates or not category:
        return 'title/'+sha(title.casefold())[:20]+'/'+day
    return '/'.join((candidates[0],category,day))

def classify(name,title,info,m):
    s=title+' '+info
    models=products(title)
    firms,areas=m.match(s)
    named,_=m.match(title)
    def matched_sites(text,companies):
        # A city alias cannot establish its own industrial context.
        unambiguous=AMBIGUOUS.sub(' ',text)
        return sorted(k for k,p in m.facilities.items() if p.search(unambiguous) or
                      (k=='amkor-peoria' and any(c.startswith('Amkor') for c in companies)
                       and p.search(text)) or
                      (k=='corning-harrodsburg' and any(c.startswith('Corning') for c in companies)
                       and p.search(text)))
    sites=matched_sites(s,firms)
    named_sites=matched_sites(title,named)
    if not (firms or sites or products(s)):
        _,areas=m.match(AMBIGUOUS.sub(' ',s))
    tags=topic_tags(s)
    headline=topic_tags(title)
    core=bool(re.search(r'apple\b|애플|蘋果|苹果|アイフォン',s,re.I) or
              set(tags)&{'iPhone','Mac','iPad'} or products(s))
    content=('서비스·콘텐츠' in tags and not (models or named or named_sites or
             set(headline)&{'공급차질','관세·규제','실적·가이던스','메모리·부품가격','소비자·품질','PC·태블릿'}))
    if content and name!='Apple US':
        return
    if not (core or firms or sites or 'PC·태블릿' in tags or (areas and '공급차질' in tags)
            or name in ('Sony Semiconductor','Apple US')):
        return
    reasons=(['company:'+x for x in named]+['facility:'+x for x in named_sites]+
             ['product:'+x for x in models])
    risk=re.search(TOPICS['공급차질'],title,re.I)
    evidence=bool(reasons)
    if risk:
        reasons.append('kw:'+risk.group()+'(title)')
    elif match:=re.search(TOPICS['공급차질'],info,re.I):
        reasons.append('kw:'+match.group()+'(description)')
    important=set(TOPICS)-{'iPhone','Mac','iPad','서비스·콘텐츠','제품·서비스','PC·태블릿','가격·판촉'}
    score=3 if risk and evidence else 2 if important.intersection(headline) or (
        evidence and '공급차질' in tags) else 1
    if content:
        score=1
        reasons.append('서비스·콘텐츠')
    reasons.extend('tag:'+x for x in headline if x in important)
    return dict(companies=firms,regions=areas,facilities=sites,tags=tags,review=score,
                review_reason=reasons,products=list(dict.fromkeys(models+products(info))),
                numbers=[{'text':x.group()} for x in NUMBER.finditer(title)])

def sources(day=None):
    day=day or datetime.now(KST).date().isoformat()
    cfg=json.loads((ROOT/'config/sources.json').read_text())
    feeds=cfg['feeds'].copy()
    for name,(lang,country,query) in cfg['search'].items():
        if day>cfg.get('search_expires',{}).get(name,'9999-12-31'):
            continue
        feeds['Search/'+name]='https://news.google.com/rss/search?'+urlencode(
         dict(q=query+' when:7d',hl=lang,gl=country,ceid=country+':'+lang.split('-')[0]))
    return feeds
def fetch(pair):
    name,base=pair
    for attempt in range(2):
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
            if isinstance(e,HTTPError) and e.code in (401,403,404,429):break
            if not attempt:time.sleep(2)
    return name,[],err

def write(path,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(data,encoding='utf-8')
def rows(path):
    if path.exists():
        with path.open(encoding='utf-8') as f:
            for line in f:
                if line.strip():yield json.loads(line)

def title_key(title,publisher,norm=''):
    text=title.casefold().strip()
    for name in (publisher,norm):
        if name:
            text=re.sub(r'\s+[-–—]\s+'+re.escape(name.casefold().strip())+r'\s*$','',text)
    return sha(re.sub(r'[\W_]+','',text) or text)[:20]


def source_tier(domain,norm,tiers):
    parts=domain.casefold().split('.')
    for i in range(len(parts)-1):
        key='.'.join(parts[i:])
        if key in tiers:
            return tiers[key]
    # Official status requires a registered host.
    fallback=tiers.get(norm.casefold(),'C')
    return 'C' if fallback=='A' else fallback


def rank(a):
    # Compare publication days first so source quality breaks same-day ties.
    date=a['feed_date'] or ''
    return (date[:10],a['review'],'DCBA'.index(a.get('tier','C')),a.get('outlets',0),date)


def groups(today,aliases):
    # Only the last correction per ID represents a headline. Older rows remain immutable.
    latest={a['id']:a for a in today}
    articles=[]
    for a in latest.values():
        b=a.copy()
        if 'publisher_norm' not in b:
            b['publisher_norm']=publication(b['feed'],b['publisher'],b['url'],'',aliases)[0]
        if 'event_key' not in b:
            b['products']=products(b['title'])
            b['event_key']=event_key(b)
        if 'title_key' not in b:
            b['title_key']=title_key(b['title'],b['publisher'],b['publisher_norm'])
        articles.append(b)

    # Join equal events first, then exact normalized headlines across feeds.
    parent=list(range(len(articles)))
    def root(i):
        while parent[i]!=i:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    for field in ('event_key','title_key'):
        seen={}
        for i,a in enumerate(articles):
            key=a[field]
            if key:
                parent[root(i)]=root(seen.setdefault(key,i))
    buckets=defaultdict(list)
    for i,a in enumerate(articles):
        buckets[root(i)].append(a)
    return list(buckets.values())


def alert_reasons(a,core):
    if a['review']!=3 or not (a.get('tier') in ('A','B') or a['outlets']>=2):
        return []
    matches=(['product:'+x for x in a.get('products',[])]+
             ['facility:'+x for x in a.get('facilities',[])]+
             ['company:'+x for x in a['companies'] if x in core])
    if not matches:
        return []
    evidence=['review:3']
    if a.get('tier') in ('A','B'):
        evidence.append('tier:'+a['tier'])
    if a['outlets']>=2:
        evidence.append('outlets:'+str(a['outlets']))
    return evidence+matches


def summarize(bucket,core):
    names={}
    for a in bucket:
        name=a['publisher_norm']
        if name and name!='news.google.com':
            names.setdefault(name.casefold(),name)
    outlets=sorted(names.values(),key=str.casefold)
    for a in bucket:
        a['outlets']=len(outlets)
    candidates=[a for a in bucket if 'tier' in a and alert_reasons(a,core)]
    best=max(candidates or bucket,key=rank)
    tags=sorted({tag for a in bucket for tag in a['tags']})
    return dict(best,tags=tags,outlets=len(outlets),publishers=outlets,alert=bool(candidates))


def shortlist(ordered):
    # Reserve slots for scarce tags, sharing a slot when a story covers several tags.
    counts=defaultdict(int)
    for a in ordered:
        for tag in a['tags']:
            counts[tag]+=1
    need={k:min(v,3) for k,v in counts.items()}
    chosen=set()
    while len(chosen)<40 and any(v>0 for v in need.values()):
        def gain(i):
            return sum(1+1/counts[t] for t in ordered[i]['tags'] if need[t]>0)
        i=max((i for i in range(len(ordered)) if i not in chosen),key=gain)
        chosen.add(i)
        for tag in ordered[i]['tags']:
            need[tag]-=1
    for i in range(len(ordered)):
        if len(chosen)>=40:
            break
        chosen.add(i)
    return [ordered[i] for i in sorted(chosen)]


def bullet(a):
    title=html.escape(a['title']).replace('[','(').replace(']',')').replace('!','')
    names=', '.join(re.sub(r'[^\w ./가-힣-]','',p) for p in a['publishers'])
    return (f"- {a['id']} · {(a['feed_date'] or '날짜 미상')[:10]} · "
            f"{a['outlets']}개 매체({names}) · {','.join(a['tags'])} · [{title}](<{a['url']}>)")


def reading_list(folder,day,run,coverage,total,ordered):
    compact=[dict(id=a['id'],title=a['title'],source=a['publisher'],date=a['feed_date'],
                  tags=a['tags'],review=a['review'],event_key=a['event_key'],title_key=a['title_key'],
                  outlets=a['outlets'],publishers=a['publishers']) for a in ordered]
    write(folder/'headlines.jsonl',''.join(dump(a)+'\n' for a in compact))
    lines=['# 공개 기사 검토 목록 · '+day,'',f'수집 {run} / 상태 {coverage} / 당일 누적 {total}건',
           '',f'검토 대상 최대 40건 · 전체 {len(ordered)}개 묶음은 [headlines.jsonl](headlines.jsonl) 참조.',
           '매체 수는 재인용 포함. 원문·발생일·공급 관계는 [기사 이력](news.jsonl)에서 별도 확인 필요.','']
    alerts=[a for a in ordered if a['alert']]
    lines[2:2]=[f'## 긴급 후보 {len(alerts)}건','',*map(bullet,alerts),'','## 일반 검토','']
    lines.extend(bullet(a) for a in shortlist(ordered) if not a['alert'])
    write(folder/'review.md','\n'.join(lines)+'\n')


def record(out,results,now):
    m=Matcher()
    now=now.astimezone(KST).replace(microsecond=0)
    day=now.date().isoformat()
    folder=out/day
    prior=folder/'status.json'
    if prior.exists():
        previous=datetime.fromisoformat(json.loads(prior.read_text())['collected'])
        now=max(now,previous.astimezone(KST).replace(microsecond=0)+timedelta(seconds=1))
    run=now.isoformat(timespec='seconds')
    history={}; seen=set(); index=[]
    for f in sorted(out.glob('????-??-??/news.jsonl')):
        for a in rows(f):
            history[a['id']]=a
            seen.add((a['id'],a['version']))
    today=list(rows(folder/'news.jsonl'))
    allowed=json.loads((ROOT/'config/sources.json').read_text()).get('undated_ok',[])
    aliases={r['alias'].casefold():r['canonical'] for r in table('config/publishers.csv')}
    tiers={r['domain_or_publisher'].casefold():r['tier'] for r in table('config/source_tiers.csv')}
    stats={}; added=0
    for name,items,err in results:
        latest=max((i[2] for i in items if i[2]<=run),default='')
        state='error' if err else 'undated' if not latest else 'ok'
        if latest and not err and name!='Sony Semiconductor' and (now-datetime.fromisoformat(latest)).days>7:state='stale'
        stat=stats[name]=dict(status=state,error=err,entries=len(items),saturated=len(items)>=100,latest=latest,added=0,rejected=0)
        stat['note']=('날짜 미상 허용' if name in allowed else '날짜 확인 필요') if state=='undated' else ''
        stat.update(filtered=0,duplicates=0,expired_items=0)
        for title,link,date,publisher,info,*origin in items:
            link=url(link)
            if not title or not link or date>run:
                stat['rejected']+=1
                continue
            if date and (now-datetime.fromisoformat(date)).days>30:
                stat["expired_items"]+=1
                continue
            tags=classify(name,title,info,m)
            if not tags:
                stat["filtered"]+=1
                continue
            key=sha(link)[:20]
            version=sha(dump([title,date,publisher]))[:16]
            if (key,version) in seen:
                stat["duplicates"]+=1
                continue
            norm,domain=publication(name,publisher,link,origin[0] if origin else '',aliases)
            a=dict(publisher_norm=norm,domain=domain,id=key,version=version,previous=history.get(key,{}).get('version'),observed=run,
                   feed_date=date or None,feed=name,publisher=publisher,title=title,url=link,**tags)
            a['tier']=source_tier(domain,norm,tiers)
            if a['tier']=='D':
                a['review']=1
                a['review_reason'].append('tier:D')
            a['event_key']=event_key(a)
            a['title_key']=title_key(title,publisher,norm)
            today.append(a);history[key]=a;seen.add((key,version))
            stat['added']+=1;added+=1
    # Chronological append order preserves corrections. Search links can repeat the same original claim.
    buckets=groups(today,aliases)
    counts={}
    ordered=[]
    for bucket in buckets:
        summary=summarize(bucket,m.core)
        ordered.append(summary)
        for a in bucket:
            counts[a['id']]=summary['outlets']
    for a in today[len(today)-added:]:
        a['outlets']=counts[a['id']]
        a['alert_reason']=alert_reasons(a,m.core)
        a['alert']=bool(a['alert_reason'])
    ordered.sort(key=rank,reverse=True)
    # Preserve every previously published byte, including legacy field order.
    news=folder/'news.jsonl'
    folder.mkdir(parents=True,exist_ok=True)
    with news.open('ab+') as stream:
        if added and stream.tell():
            stream.seek(-1,2)
            if stream.read(1)!=b'\n':
                stream.write(b'\n')
        for a in today[len(today)-added:]:
            stream.write((dump(a)+'\n').encode('utf8'))
    coverage='failed' if all(s['status']=='error' for s in stats.values()) else (
        'partial' if any(s['status'] in ('error','stale') for s in stats.values()) else 'ok')
    info=dict(schema=1,day=day,collected=run,coverage=coverage,new_this_run=added,
              day_records=len(today),sources=stats)
    write(folder/'status.json',json.dumps(info,ensure_ascii=False,indent=2)+'\n')
    reading_list(folder,day,run,coverage,len(today),ordered)
    for f in sorted(out.glob('????-??-??/news.jsonl')):
        files={x.name:hashlib.sha256(x.read_bytes()).hexdigest() for x in f.parent.iterdir() if x.name in ('news.jsonl','status.json','review.md','headlines.jsonl')}
        index.append(dict(day=f.parent.name,sha256=files))
    write(out/'index.json',json.dumps(dict(schema=1,latest=day,days=index),indent=2)+'\n')
    write(out/'latest.json',dump(dict(day=day,collected=run,coverage=coverage,records=len(today),batch=sha(dump(index[-1]))[:16]))+'\n')
    return info

if __name__=='__main__':
    with ThreadPoolExecutor(max_workers=4) as pool:
        results=list(pool.map(fetch,sources().items()))
    report=record(ROOT/'exports',results,datetime.now(KST))
    print(json.dumps(report,ensure_ascii=False,indent=2))
