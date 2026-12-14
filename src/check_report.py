"""Offline editorial checks for source links in the published part of a report."""
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

LINK = re.compile(r'\]\(<?(https://[^\s<>)]*)>?\)')
GRADE = re.compile(r'\[(공식|리포트|보도|루머)\]')
TRANSLITERATED = re.compile(r'티에스엠씨|나인투파이브맥|엘지에너지솔루션|맥루머스|아이폰|맥북|아이패드')


def article_url(value):
    try:
        parsed = urlsplit(value)
        path = parsed.path.strip('/')
        # A dated BLS release is an individual document under /archives/.
        if parsed.netloc == 'www.bls.gov' and re.fullmatch(r'news.release/archives/cpi_[0-9]{8}\.htm', path):
            return parsed.scheme == 'https'
        return bool(parsed.scheme == 'https' and parsed.hostname and parsed.username is None
                    and parsed.password is None and path and parsed.hostname != 'news.google.com'
                    and not re.search(r'(?:^|/)(?:archives?|category|tags?)(?:/|$)', path, re.I))
    except ValueError:
        return False


def warnings(content):
    body = re.split(r'^#{2,6}\s+수집(?:·검토)? (?:범위|현황)\s*$', content, flags=re.M)[0]
    for number, line in enumerate(body.splitlines(), 1):
        if TRANSLITERATED.search(line):
            yield number, '고유명사 공식 표기 확인'
        bullet = line.lstrip().startswith(('- ', '* ', '+ '))
        table = line.startswith('|') and not line.startswith(('| 축 |', '|---'))
        if bullet or table:
            links = LINK.findall(line)
            if not any(map(article_url, links)):
                yield number, '개별 원문 HTTPS 링크 필요'
            if not GRADE.search(line):
                yield number, '근거 등급 필요'


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        for number, reason in warnings(Path(arg).read_text(encoding='utf-8')):
            print(f'::warning line={number}::{reason}')
