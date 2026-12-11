"""Conservative evidence labels and same-day syndication groups."""
import hashlib
import re
import unicodedata
from collections import defaultdict

OFFICIAL = ('apple.com', 'tsmc.com', 'sony-semicon.com', 'ebara.com')
RESEARCH = ('idc.com', 'counterpointresearch.com', 'omdia.tech.informa.com', 'trendforce.com', 'canalys.com')
PRESS = ('reuters.com', 'bloomberg.com', 'macrumors.com', '9to5mac.com', 'appleinsider.com')
SPECULATION = re.compile(r'\b(?:rumou?rs?|leaks?|reportedly|could|might)\b|루머|설에 따르면|傳聞|据传|との噂', re.I)


def known(domain, hosts):
    return any(domain == host or domain.endswith('.' + host) for host in hosts)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()[:20]


def evidence(article):
    domain = article['domain']
    title = unicodedata.normalize('NFKC', article['title']).casefold()
    publisher = unicodedata.normalize('NFKC', article['publisher']).casefold()
    title = title.removesuffix(' - ' + publisher)
    normalized = ' '.join(re.findall(r'[^\W_]+', title))
    tier, level = 'unrated', '보도'
    if known(domain, OFFICIAL):
        tier, level = 'primary', '공식'
    elif known(domain, RESEARCH):
        tier, level = 'research', '리포트'
    elif known(domain, PRESS):
        tier = 'press'
    if SPECULATION.search(title):
        level = '루머'
    title_key = digest(normalized or article['id'])
    day = (article['feed_date'] or article['observed'])[:10]
    # Keep names, numbers and negations; do not infer shared events from similar topics.
    event_key = digest('|'.join((day, article['axis'], ','.join(sorted(article['product'])), title_key)))
    return dict(tier=tier, evidence_level=level, title_key=title_key, event_key=event_key)


def attach_outlets(articles, new_articles):
    groups = defaultdict(set)
    for article in articles:
        if 'event_key' in article:
            outlet = article['domain'] or article['publisher']
            if outlet:
                groups[article['event_key']].add(outlet)
    for article in new_articles:
        article['outlets'] = sorted(groups[article['event_key']])
