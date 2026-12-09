import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src.collect import KST, record, rows


class Legacy(unittest.TestCase):
    def test_same_day_legacy_and_search(self):
        now = datetime(2026,12,9,10,tzinfo=KST)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/'2026-12-09/news.jsonl'
            item = ('iPhone Duo', 'https://example.org/a', now.isoformat(), 'First', '')
            record(root,[('First',[item],None)],now)
            old, = rows(path)
            for field in ('event_key','publisher_norm','domain','title_key','outlets','products',
                          'numbers','review_reason','tier','alert','alert_reason'):
                old.pop(field,None)
            raw = (json.dumps(old)+'\n').encode()
            path.write_bytes(raw)
            search = ('iPhone Duo! - Second','https://news.google.com/x',now.isoformat(),
                      'Second','','second.example')
            record(root,[('Search/Test',[search],None)],now)
            self.assertTrue(path.read_bytes().startswith(raw))
            _,new = rows(path)
            self.assertEqual(new['outlets'],2)
            group, = rows(path.with_name('headlines.jsonl'))
            self.assertEqual(group['publishers'],['First','Second'])
