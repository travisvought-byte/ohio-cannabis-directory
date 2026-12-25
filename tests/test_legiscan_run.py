"""pipeline.legiscan_votes.run: a dataset suspension stops further downloads; a partial run keeps other states' log."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.legiscan_votes as lv


class RunTest(unittest.TestCase):
    def test_suspension_stops_the_run_and_log_keeps_others(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            (out / '_run-log.json').write_text(json.dumps({'run_on': '2026-12-23', 'states': [
                {'state': 'AK', 'ok': True, 'roll_calls': 77}, {'state': 'MI', 'ok': True}]}))
            calls = []

            def fake(op, **params):
                calls.append((op, params.get('state')))
                raise RuntimeError('LegiScan getDataset: {"message": "Your access to datasets has been suspended"}')
            with mock.patch.object(lv, 'OUT', out), mock.patch.object(lv, 'call', fake), \
                    mock.patch.dict(os.environ, {'LEGISCAN_API_KEY': 'x'}):
                lv.run(['MI', 'WV', 'HI'])
            self.assertEqual(calls, [('getDatasetList', 'MI')])
            log = {e['state']: e for e in json.loads((out / '_run-log.json').read_text())['states']}
            self.assertEqual(sorted(log), ['AK', 'HI', 'MI', 'WV'])
            self.assertTrue(log['AK']['ok'])
            self.assertIn('not tried', log['WV']['error'])
            self.assertFalse(log['MI']['ok'])


if __name__ == '__main__':
    unittest.main()
