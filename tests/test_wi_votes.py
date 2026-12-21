import unittest
from datetime import date
from pathlib import Path

from pipeline import votes_common as vc
from pipeline import wi_votes as w

FIX = Path(__file__).parent / 'fixtures' / 'wi'
AB440 = {'label': 'AB 440', 'status': 'A - Veto Sustained',
         'title': 'Relating to: butane extraction of resin from marijuana plants and providing a penalty.',
         'link': 'https://docs.legis.wisconsin.gov/2021/proposals/reg/asm/bill/ab440'}
AB1 = {'label': 'AB 1', 'status': 'A - Vetoed', 'title': 'Relating to: x', 'link': 'https://docs.legis.wisconsin.gov/2025/proposals/reg/asm/bill/ab1'}


class TestWisconsin(unittest.TestCase):
    def setUp(self):
        w.SKIPPED.clear()
        w.NOT_READ.clear()

    def test_sessions(self):
        self.assertEqual(w.sessions(date(2026, 12, 21)), [2025, 2023, 2021, 2019, 2017])
        self.assertEqual(w.sessions(date(2027, 1, 5)), [2027, 2025, 2023, 2021, 2019, 2017])

    def test_bill_list(self):
        b = w.bills((FIX / 'bills-asm-2025.html').read_text())
        self.assertEqual(b['AB503']['title'], 'Relating to: the definition of hemp. (FE)')
        self.assertEqual(b['AB503']['status'], 'A - State Affairs')
        self.assertEqual(b['AB503']['link'], 'https://docs.legis.wisconsin.gov/2025/proposals/reg/asm/bill/ab503')
        picked = sorted(k for k, v in b.items() if vc.CANNABIS.search(v['title']))
        self.assertEqual(picked, ['AB1061', 'AB1112', 'AB503', 'AB547', 'AB680', 'AB747'])

    def test_vote_list(self):
        rows = w.votes_list((FIX / 'votes-senate-2019.html').read_text())
        self.assertEqual(rows[0], ('https://docs.legis.wisconsin.gov/2019/related/votes/senate/sv0059', 'sv0059', 'REG',
                                   'SB188', 'PASSAGE'))
        self.assertIn('TABLE AMENDMENT', [r[4] for r in rows])

    def test_senate_roll_call(self):
        people = {}
        url = 'https://docs.legis.wisconsin.gov/2021/related/votes/senate/sv0207'
        r = w.roll_for(2021, 'S', 'AB440', AB440, url, (FIX / 'sv0207-2021.html').read_text(), people)
        self.assertEqual((r['date'], r['chamber'], r['motion'], r['passage'], r['seq']), ('2022-01-25', 'S', 'CONCURRENCE', True, 207))
        self.assertEqual(r['tally'], {'yea': 21, 'nay': 12, 'not_voting': 0})
        self.assertEqual(len(r['votes']), 33)
        self.assertIn(('S2021-kapenga', 'Yea'), r['votes'])
        self.assertIn(('S2021-erpenbach', 'Nay'), r['votes'])
        self.assertIsNone(people['S2021-kapenga']['party'])
        self.assertEqual((r['year_start'], r['year_end'], r['session_name']), (2021, 2022, '2021 Regular Session'))

    def test_assembly_roll_call(self):
        people = {}
        url = 'https://docs.legis.wisconsin.gov/2025/related/votes/assembly/av0005'
        r = w.roll_for(2025, 'A', 'AB1', AB1, url, (FIX / 'av0005-2025.html').read_text(), people)
        self.assertEqual((r['date'], r['passage'], r['tally']), ('2025-02-19', True, {'yea': 54, 'nay': 44, 'not_voting': 1, 'paired': 0}))
        self.assertIn(('A2025-stubbs', 'Not voting'), r['votes'])
        self.assertEqual(people['A2025-allen']['party'], 'R')
        self.assertEqual(people['A2025-vos']['role'], 'Speaker')
        self.assertEqual(sum(1 for _, v in r['votes'] if v == 'Yea'), 54)

    def test_mismatch_skipped(self):
        page = (FIX / 'sv0207-2021.html').read_text().replace('AYES - 21', 'AYES - 22')
        self.assertIsNone(w.roll_for(2021, 'S', 'AB440', AB440, 'u', page, {}))
        page = (FIX / 'av0005-2025.html').read_text().replace('PAIRED - 0', 'PAIRED - 2')
        self.assertIsNone(w.roll_for(2025, 'A', 'AB1', AB1, 'u', page, {}))
        page = (FIX / 'sv0207-2021.html').read_text()
        self.assertIsNone(w.roll_for(2021, 'S', 'AB441', AB440, 'u', page, {}))  # page is for another bill
        self.assertEqual(len(w.SKIPPED), 3)

    def test_record(self):
        people = {}
        r = w.roll_for(2021, 'S', 'AB440', AB440, 'https://docs.legis.wisconsin.gov/2021/related/votes/senate/sv0207',
                       (FIX / 'sv0207-2021.html').read_text(), people)
        rec = w.record([r], people)
        self.assertEqual(rec['state'], 'WI')
        self.assertEqual(rec['roll_calls'][0]['yea'], 21)
        self.assertTrue(rec['roll_calls'][0]['is_passage'])
        self.assertEqual(rec['bills'][0]['state_link'], AB440['link'])


if __name__ == '__main__':
    unittest.main()
