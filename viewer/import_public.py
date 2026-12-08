"""Offline reader. No HTTP, credentials, Git commands, or ZIP extraction."""
import argparse,csv,hashlib,io,json,re,sqlite3,zipfile
from pathlib import Path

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
        firms=table('reference/suppliers.csv')
        db.execute('DELETE FROM suppliers')
        db.executemany('INSERT INTO suppliers VALUES(?,?,?,?)',[(a['supplier'],a['country'],a['region'],a['fy2023_pdf_page']) for a in firms])
        data=dict(news=[json.loads(x[0]) for x in db.execute('SELECT record FROM news ORDER BY day DESC,rowid DESC')],
            reports=list(db.execute("SELECT path,body FROM reports ORDER BY substr(path,instr(substr(path,9),'/')+9,10) DESC,length(path) DESC,path DESC")),
            status=json.loads(db.execute('SELECT body FROM status ORDER BY day DESC LIMIT 1').fetchone()[0]),
            firms=firms,updates=table('reference/updates.csv'),aliases=table('config/aliases.csv'),regions=table('config/regions.csv'))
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
