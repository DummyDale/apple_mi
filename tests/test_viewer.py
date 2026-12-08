import hashlib,json,sqlite3,tempfile,unittest,zipfile
from pathlib import Path
from viewer.import_public import build

class Viewer(unittest.TestCase):
    def test_import(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)
            z=out/'input.zip'
            day='2026-12-07'
            news=json.dumps(dict(id='a',version='b',title='</script><script>alert(1)</script>'))
            files={'news.jsonl':news,'status.json':'{}'}
            hashes={k:hashlib.sha256(v.encode()).hexdigest() for k,v in files.items()}
            def pack():
                with zipfile.ZipFile(z,'w') as f:
                    for path in ('reference/suppliers.csv','reference/updates.csv','config/aliases.csv','config/regions.csv'):
                        f.write(path,'main/'+path)
                    f.writestr('main/exports/index.json',json.dumps(dict(schema=1,days=[dict(day=day,sha256=hashes)])))
                    for name,text in files.items():f.writestr('main/exports/'+day+'/'+name,text)
                    f.writestr('main/reports/daily/2026-12-07.md','sample')
                    f.writestr('../outside','ignore')
            pack()
            for _ in range(2):self.assertEqual(build(z,out),(1,1,761))
            self.assertNotIn('</script><script>alert',(out/'apple_mi.html').read_text(encoding='utf8'))
            files['news.jsonl']='{}'
            pack()
            with self.assertRaises(ValueError):build(z,out)
            with sqlite3.connect(out/'apple_public.sqlite') as db:
                self.assertEqual(db.execute('SELECT count(*) FROM news').fetchone()[0],1)
