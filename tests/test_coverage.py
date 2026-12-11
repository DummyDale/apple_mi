import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from src import collect
from src.coverage_rules import coverage


class Coverage(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(coverage({'Nikkei Asia': {'status': 'undated'}}), 'ok')

    def test_partial(self):
        for state in ('error', 'stale'):
            self.assertEqual(coverage({'a': {'status': 'ok'}, 'b': {'status': state}}), 'partial')

    def test_failed(self):
        self.assertEqual(coverage({'a': {'status': 'error'}}), 'failed')

    def test_rerun_time(self):
        now = datetime(2026, 12, 11, 9, tzinfo=collect.KST)
        with tempfile.TemporaryDirectory() as tmp:
            first = collect.record(Path(tmp), [], now)
            second = collect.record(Path(tmp), [], now)
            self.assertGreater(datetime.fromisoformat(second['collected']), datetime.fromisoformat(first['collected']))
