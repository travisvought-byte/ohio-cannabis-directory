"""carry_forward (pipeline/votes_common.py): roll calls whose source could not be reached this run are kept from the
last published file and marked. Made-up records; no network."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import votes_common as vc


def rc(bill, n, people, source):
    return {'session_name': '2021-2022 Regular Session', 'year_start': 2021, 'year_end': 2022, 'bill': bill,
            'title': 'Marihuana: licensing', 'bill_link': f'https://example.org/{bill}', 'date': f'2022-03-0{n}',
            'chamber': 'H', 'committee': None, 'motion': f'passed (roll call {n})', 'passage': True, 'seq': n,
            'source': source, 'votes': [(p, 'Yea') for p in people]}


PEOPLE = {'H2021-ann': {'name': 'Ann'}, 'H2021-bob': {'name': 'Bob'}}


class TestCarryForward(unittest.TestCase):
    def test_keeps_unreachable(self):
        old = vc.build_record('XX', [rc('HB 1', 1, ['H2021-ann'], 'https://example.org/j1'),
                                     rc('HB 2', 2, ['H2021-bob'], 'https://example.org/j2'),
                                     rc('HB 3', 3, ['H2021-bob'], 'https://example.org/j3')], PEOPLE, {}, {})
        old['checked_on'] = '2026-11-01'
        new = vc.build_record('XX', [rc('HB 1', 1, ['H2021-ann'], 'https://example.org/j1')], PEOPLE, {}, {})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(vc, 'OUT', Path(d)):
            (Path(d) / 'XX.json').write_text(json.dumps(old), encoding='utf-8')
            out = vc.carry_forward('XX', new, failed_bills={'XX|2021-2022 Regular Session|HB 2'})
        ids = [r['roll_call_id'] for r in out['roll_calls']]
        self.assertEqual(len(ids), 2)  # HB 3 was read this run and had no roll call: it is not brought back
        kept = [r for r in out['roll_calls'] if r['bill_number'] == 'HB 2'][0]
        self.assertEqual(kept['carried_forward_from'], '2026-11-01')
        self.assertIn('XX-H2021-bob', out['people'])
        self.assertEqual([b['bill_number'] for b in out['bills']], ['HB 2', 'HB 1'])
        self.assertEqual(out['sessions'][0]['cannabis_bills'], 2)
        self.assertEqual(out['rules']['carried_forward']['count'], 1)

    def test_by_journal_link_and_nothing_failed(self):
        old = vc.build_record('XX', [rc('HB 2', 2, ['H2021-bob'], 'https://example.org/j2')], PEOPLE, {}, {})
        new = vc.build_record('XX', [rc('HB 1', 1, ['H2021-ann'], 'https://example.org/j1')], PEOPLE, {}, {})
        with tempfile.TemporaryDirectory() as d, mock.patch.object(vc, 'OUT', Path(d)):
            (Path(d) / 'XX.json').write_text(json.dumps(old), encoding='utf-8')
            same = vc.carry_forward('XX', json.loads(json.dumps(new)))
            self.assertEqual(len(same['roll_calls']), 1)
            out = vc.carry_forward('XX', new, failed_links={'https://example.org/j2'})
        self.assertEqual(len(out['roll_calls']), 2)


if __name__ == '__main__':
    unittest.main()
