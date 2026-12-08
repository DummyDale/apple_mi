"""Offline reader. No HTTP, credentials, Git commands, or ZIP extraction."""
import argparse,csv,hashlib,io,json,re,sqlite3,zipfile
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

def issue_record(line):
    entry = json.loads(line)
    fields = ('topic_id', 'title', 'date', 'status', 'fact', 'impact', 'check', 'url')
    if not isinstance(entry, dict) or any(
        not isinstance(entry.get(key), str) or not entry[key].strip() for key in fields
    ):
        raise ValueError('이슈 기록의 필수 항목 누락')
    if date.fromisoformat(entry['date']).isoformat() != entry['date']:
        raise ValueError('잘못된 이슈 날짜')
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', entry['topic_id']):
        raise ValueError('잘못된 이슈 ID')
    if entry['status'] not in {'신규', '변경', '정정', '복구', '종료'}:
        raise ValueError('잘못된 이슈 상태')
    ids = entry.get('article_ids')
    if not isinstance(ids, list) or not all(
        isinstance(key, str) and re.fullmatch(r'[0-9a-f]{20}', key) for key in ids
    ):
        raise ValueError('잘못된 기사 ID')
    url = urlsplit(entry['url'])
    if url.scheme != 'https' or not url.hostname or url.username or url.password:
        raise ValueError('잘못된 이슈 근거 링크')
    identity = json.dumps([entry['topic_id'], entry['date'], entry['fact']], ensure_ascii=False)
    return hashlib.sha256(identity.encode()).hexdigest(), entry


def build(archive,dest):
    dest=Path(dest).resolve()
    dest.mkdir(parents=True,exist_ok=True)
    template=Path(__file__).with_name('viewer.html').read_text(encoding='utf-8')
    with zipfile.ZipFile(archive) as z, sqlite3.connect(dest/'apple_public.sqlite') as db:
        names=z.namelist()
        roots=[n[:-len('exports/index.json')] for n in names if re.fullmatch(r'[^/]+/exports/index\.json',n)]
        if len(roots)!=1 or len(set(names))!=len(names):raise ValueError('Unexpected archive structure')
        root=roots[0]
        def read(name):
            item=z.getinfo(root+name)
            if item.file_size>40_000_000:raise ValueError('Oversized file')
            return z.read(item)
        def table(name):
            return list(csv.DictReader(io.StringIO(read(name).decode('utf-8-sig'))))
        index=json.loads(read('exports/index.json'))
        if index['schema']!=1:raise ValueError('Unknown schema')
        db.executescript('''CREATE TABLE IF NOT EXISTS news(id TEXT,version TEXT,day TEXT,record TEXT,PRIMARY KEY(id,version));
            CREATE TABLE IF NOT EXISTS reports(path TEXT PRIMARY KEY,body TEXT);
            CREATE TABLE IF NOT EXISTS status(day TEXT PRIMARY KEY,body TEXT);
            CREATE TABLE IF NOT EXISTS issue_entries(id TEXT PRIMARY KEY, source_path TEXT, body TEXT);
            CREATE TABLE IF NOT EXISTS notes(id TEXT PRIMARY KEY,note TEXT);
            CREATE TABLE IF NOT EXISTS suppliers(name TEXT,country TEXT,region TEXT,page TEXT);''')
        for item in index['days']:
            day=item['day']
            if not re.fullmatch(r'\d{4}-\d\d-\d\d',day):raise ValueError('Bad date')
            for fn in ('news.jsonl','status.json'):
                raw=read('exports/'+day+'/'+fn)
                if hashlib.sha256(raw).hexdigest()!=item['sha256'][fn]:raise ValueError('Checksum mismatch '+day+'/'+fn)
                if fn=='status.json':
                    db.execute('INSERT OR REPLACE INTO status VALUES(?,?)',(day,raw.decode()))
                else:
                    for line in raw.decode().split('\n'):
                        if not line:continue
                        a=json.loads(line)
                        db.execute('INSERT OR IGNORE INTO news VALUES(?,?,?,?)',(a['id'],a['version'],day,line))
        for name in names:
            path=name.removeprefix(root)
            if re.fullmatch(r'reports/(daily|weekly|monthly)/[a-zA-Z0-9._-]+\.md',path):
                db.execute('INSERT OR REPLACE INTO reports VALUES(?,?)',(path,read(path).decode('utf-8')))
            if re.fullmatch(r'reports/events/\d{4}-\d\d-\d\d(?:-v\d+)?\.jsonl', path):
                db.execute('DELETE FROM issue_entries WHERE source_path=?', (path,))
                for line in read(path).decode('utf-8').splitlines():
                    if line.strip():
                        key, entry = issue_record(line)
                        db.execute('INSERT OR IGNORE INTO issue_entries VALUES(?,?,?)',
                                   (key, path, json.dumps(entry, ensure_ascii=False)))
        facilities = table('reference/facilities.csv') if root+'reference/facilities.csv' in names else []
        firms=table('reference/suppliers.csv')
        db.execute('DELETE FROM suppliers')
        db.executemany('INSERT INTO suppliers VALUES(?,?,?,?)',[(a['supplier'],a['country'],a['region'],a['fy2023_pdf_page']) for a in firms])
        data=dict(news=[json.loads(x[0]) for x in db.execute('SELECT record FROM news ORDER BY day DESC,rowid DESC')],
            reports=list(db.execute("SELECT path,body FROM reports ORDER BY substr(path,instr(substr(path,9),'/')+9,10) DESC,length(path) DESC,path DESC")),
            status=json.loads(db.execute('SELECT body FROM status ORDER BY day DESC LIMIT 1').fetchone()[0]),
            firms=firms, facilities=facilities,
            issues=[json.loads(row[0]) for row in db.execute('SELECT body FROM issue_entries ORDER BY substr(source_path,16,10),length(source_path),source_path,rowid')],
            updates=table('reference/updates.csv'),aliases=table('config/aliases.csv'),regions=table('config/regions.csv'))
        payload=json.dumps(data,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
        page=template.replace('/*PUBLIC_DATA*/null',payload)
        tmp=dest/'apple_mi.tmp'
        tmp.write_text(page,encoding='utf-8')
    tmp.replace(dest/'apple_mi.html')
    return len(data['news']),len(data['reports']),len(firms)

if __name__=='__main__':
    ap=argparse.ArgumentParser(description='Import a downloaded GitHub source ZIP without network access.')
    ap.add_argument('zip',type=Path)
    ap.add_argument('--out',type=Path,default=Path.home()/'AppleMI_Offline')
    args=ap.parse_args()
    n,r,f=build(args.zip,args.out)
    print(f'{n} news records, {r} reports, {f} supplier locations')
    print((args.out/'apple_mi.html').resolve())
