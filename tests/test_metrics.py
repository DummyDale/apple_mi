import hashlib
import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src import collect, metrics


class Metrics(unittest.TestCase):
    def test_source_units_and_dates(self):
        data = [{'公司代號': '2330', '資料年月': '11302', '營業收入-當月營收': '15,300'}]
        value, = metrics.monthly(lambda _: json.dumps(data))
        self.assertEqual((value['value'], value['period_end']), ('15300000', '2024-02-29'))
        path = '/newsroom/2026/11/apple-reports-fourth-quarter-results/'
        pages = {metrics.COMPANY_NEWS: f'<a href="{path}">Results</a>', metrics.APPLE + path:
                 '<p>fiscal 2026 fourth quarter ended September 26, 2026. '
                 'The Company posted quarterly revenue of <b>$114.5 billion</b>.</p>'}
        value, = metrics.quarterly(pages.__getitem__)
        self.assertEqual((value['period'], value['value']), ('FY2026-Q4', '114500000000'))
        self.assertEqual(value['currency'], 'USD')
        self.assertEqual({v['product'] for v in metrics.verified_categories()},
                         {'iphone','mac','ipad','services','wearables_home_accessories'})

    def test_dedup_revision_and_checksum(self):
        now = datetime(2026, 12, 11, 9, tzinfo=collect.KST)
        data = metrics.verified_categories()[:1]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def collect_once():
                return collect.record(root, [], now, (data, {}))
            self.assertEqual(collect_once()['new_metrics'], 1)
            self.assertEqual(collect_once()['new_metrics'], 0)
            data[0]['value'] = '123'
            self.assertEqual(collect_once()['new_metrics'], 1)
            file = root/'2026-12-11/metrics.jsonl'
            a, b = collect.rows(file)
            self.assertEqual(a['id'], b['id'])
            self.assertEqual(a['version'], b['previous'])
            self.assertEqual(json.loads((root/'index.json').read_text())['days'][0]['sha256']['metrics.jsonl'],
                             hashlib.sha256(file.read_bytes()).hexdigest())

    def test_inaccessible_sources(self):
        def fail(_):
            raise OSError('offline')
        records, status = metrics.fetch_metrics(fail)
        self.assertTrue(all(s['status'] == 'error' for s in status.values()))
        self.assertTrue(all(r['product'] != 'all' for r in records))
