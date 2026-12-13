import unittest
from datetime import date
from pathlib import Path

from pipeline import mi_votes as mi

FIX = Path(__file__).parent / 'fixtures' / 'mi'


class TestMichigan(unittest.TestCase):
    def setUp(self):
        mi.SKIPPED.clear()
        self.journal = mi.journal_rolls((FIX / 'journal.html').read_text(encoding='utf-8'))

    def test_bill_list(self):
        bills = mi.bill_list((FIX / 'search.html').read_text(encoding='utf-8'))
        self.assertEqual(len(bills), 4)
        picked = [b for b in bills if mi.CANNABIS.search(b[2])]
        self.assertEqual([b[0] for b in picked], ['2023-HB-4127'])
        self.assertEqual(bills[0][3], 'referred to Committee on Tax Policy')

    def test_history(self):
        rows = mi.history((FIX / 'bill.html').read_text(encoding='utf-8'))
        self.assertEqual([r['number'] for r in rows], [545, 45, 46, 334])
        self.assertEqual(rows[0]['tally'], {'yea': 56, 'nay': 53, 'excused': 0, 'not_voting': 1})
        self.assertEqual((rows[1]['journal'], rows[1]['page'], rows[1]['date']), ('2024-SJ-02-29-021', '210', '2024-02-29'))
        self.assertEqual(rows[3]['action'], 'Senate amendment(s) concurred in')

    def test_journal_names(self):
        block = self.journal[45]
        self.assertEqual(block['yeas'][0], 21)
        self.assertEqual(len(block['yeas'][1]), 21)
        self.assertIn('McDonald Rivet', block['yeas'][1])
        self.assertEqual(len(block['nays'][1]), 17)
        self.assertEqual(block['not voting'], (0, []))

    def test_rolls(self):
        rows = mi.history((FIX / 'bill.html').read_text(encoding='utf-8'))
        people = {}
        rolls = mi.rolls_for('2023-HB-4127', 'Marihuana: licenses.', 'x', rows, {'2024-SJ-02-29-021': self.journal}, people)
        self.assertEqual(len(rolls), 1)  # roll 46 and the House journals are not in the fixture
        r = rolls[0]
        self.assertEqual((r['bill'], r['chamber'], r['session_name']), ('HB 4127', 'S', '2023-2024 Regular Session'))
        self.assertTrue(r['passage'])
        self.assertEqual(len(r['votes']), 38)
        self.assertIn('S2023-mcdonald-rivet', people)
        self.assertTrue(r['source'].endswith('/2023-2024/journal/Senate/htm/2024-SJ-02-29-021.htm'))
        self.assertEqual(len(mi.SKIPPED), 3)

    def test_mismatch_skipped(self):
        rows = [r for r in mi.history((FIX / 'bill.html').read_text(encoding='utf-8')) if r['number'] == 45]
        rows[0]['tally']['yea'] = 22
        self.assertEqual(mi.rolls_for('2023-HB-4127', 'd', 'x', rows, {'2024-SJ-02-29-021': self.journal}, {}), [])
        self.assertIn('yeas printed 21 (history 22)', mi.SKIPPED[0])

    def test_never_left_committee(self):
        self.assertTrue(mi.never_left_committee('2023-HB-4001', 'House Bill', 'referred to Committee on Regulatory Reform'))
        self.assertFalse(mi.never_left_committee('2023-HB-4001', 'House Bill', 'REFERRED TO COMMITTEE ON REGULATORY AFFAIRS'))
        self.assertTrue(mi.never_left_committee('2023-SB-0001', 'Senate Bill', 'REFERRED TO COMMITTEE ON REGULATORY AFFAIRS'))
        self.assertFalse(mi.never_left_committee('2023-SB-0001', 'Senate Bill', 'referred to Committee on Judiciary'))
        self.assertFalse(mi.never_left_committee('2023-HB-4001', 'House Bill', 'passed; given immediate effect'))

    def test_bienniums(self):
        self.assertEqual(mi.bienniums(date(2026, 12, 13))[0], '2017-2018')
        self.assertEqual(mi.bienniums(date(2026, 12, 13))[-1], '2025-2026')
        self.assertFalse(mi.rolls_for('2023-HB-4127', 'd', 'x', [], {}, {}))


if __name__ == '__main__':
    unittest.main()
