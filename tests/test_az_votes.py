"""Tests for pipeline/az_votes.py. The fixtures are pdftotext -layout text of the Arizona House and Senate Journals as the
probe workflow printed it (December 21, 2026): excerpts of real pages, each excerpt starting at a page break (form
feed) with the clerk's running head, except where noted. house_2020.txt, house_2021.txt, house_2021_june.txt and
senate_2018.txt start inside a page, so their first measures have no page head and no date. Excerpts end where the probe's printout ended, so a few
non-cannabis roll calls at the end of an excerpt are cut short; the tests use that to check that a roll call whose
names do not add up to the printed count is skipped. senate_list.html and bills.html are cut from the raw HTML of
www.azsenate.gov/senate-journals/ and www.azleg.gov/bills/ (bills.html: the start of the session list and the first
bill rows, joined)."""
import unittest
from pathlib import Path

from pipeline import az_votes as az

FIX = Path(__file__).parent / 'fixtures' / 'az'


def text(name):
    return (FIX / name).read_text(encoding='utf-8')


def by_bill(rcs, bill):
    return [r for r in rcs if r['bill'] == bill]


class TestLists(unittest.TestCase):
    def test_journal_list(self):
        rows = az.journal_list(text('senate_list.html'))
        self.assertEqual([y for _, y, _ in rows], list(range(2025, 2016, -1)))
        self.assertEqual(rows[0], ('https://www.azsenate.gov/SenateJournals/2025 Senate Journal.pdf', 2025, '03/06/2026'))

    def test_current_bills(self):
        year, words, rows = az.current_bills(text('bills.html'))
        self.assertEqual((year, words), (2026, 'Fifty-seventh Legislature - Second Regular Session'))
        self.assertEqual(rows['HCM 2002'], ('https://apps.azleg.gov/BillStatus/BillOverview/83560',
                                            'CAIR; terrorist organization; urging designation'))


class TestPages(unittest.TestCase):
    def test_heads_removed_and_dated(self):
        pages = az.pages_of(text('house_2025.txt'))
        dated = [(p['date'], p['page']) for p in pages if p['date']]
        self.assertIn(('2025-02-13', '167'), dated)
        self.assertIn(('2025-02-17', '168'), dated)
        self.assertIn(('2025-03-18', '352'), dated)
        body = '\n'.join(ln for p in pages for ln in p['lines'])
        self.assertNotIn('JOURNAL OF THE HOUSE', body)
        self.assertNotIn('Thirty-second Day', body)

    def test_senate_heads(self):
        pages = az.pages_of(text('senate_2025.txt'))
        self.assertIn(('2025-03-13', '269'), [(p['date'], p['page']) for p in pages])

    def test_special_session_cover(self):
        covers = [p['cover'] for p in az.pages_of(text('cover_2021.txt')) if p['cover']]
        self.assertEqual(covers[0], ('Special', 'First', '2021-06-15', '2021-06-17'))


class TestHouseJournal(unittest.TestCase):
    def setUp(self):
        az.SKIPPED.clear()
        self.rcs = az.journal_rolls(text('house_2025.txt'))

    def test_third_reading(self):
        rc = by_bill(self.rcs, 'HB 2179')[0]
        self.assertEqual((rc['date'], rc['page']), ('2025-02-13', '167'))
        self.assertEqual([(h, c, len(n)) for h, c, n in rc['lists']], [('AYES', 51, 51), ('NAYS', 3, 3), ('NOT VOTING', 6, 6)])
        self.assertEqual(rc['lists'][1][2], ['Chaplik', 'Kolodin', 'Sandoval'])
        self.assertIn('Speaker Montenegro', rc['lists'][0][2])
        self.assertIn('Stahl Hamilton', rc['lists'][0][2])
        self.assertEqual(rc['title'], 'An Act amending section 36-2859, ARS; relating to marijuana.')
        self.assertEqual(rc['note'], '(Requirement For Enactment Initiative Referendum)')
        self.assertTrue(rc['question'].startswith('The following measure was read the third time'))

    def test_rolls(self):
        people = {}
        rolls = az.rolls_for(2025, 'H', 'u', self.rcs, people)
        got = sorted((r['bill'], r['date']) for r in rolls)
        self.assertEqual(got, [('HB 2179', '2025-02-13'), ('HB 2179', '2025-05-06'), ('SB 1057', '2025-06-23'),
                               ('SB 1105', '2025-03-18'), ('SB 1230', '2025-06-04')])
        failed = [r for r in rolls if r['bill'] == 'SB 1230'][0]
        self.assertEqual(failed['passed'], False)
        self.assertTrue(failed['passage'])
        self.assertEqual(failed['tally'], {'yea': 13, 'nay': 39, 'not_voting': 8})
        self.assertEqual(failed['session_name'], '2025 Regular Session')
        final = [r for r in rolls if r['bill'] == 'HB 2179' and r['date'] == '2025-05-06'][0]
        self.assertIn('as amended by the Senate, was read the final time', final['motion'])
        self.assertIn('(Journal page 531)', final['motion'])
        self.assertTrue(final['passed'])
        self.assertEqual(people['H57-montenegro'], {'name': 'Montenegro', 'last_name': 'Montenegro', 'party': None,
                                                    'district': None, 'role': 'Rep'})
        self.assertIn(('H57-stahl-hamilton', 'Not voting'), final['votes'])

    def test_bill_link_only_for_matching_cannabis_bill(self):
        links = {'_year': 2025, 'HB 2179': ('https://apps.azleg.gov/BillStatus/BillOverview/1', 'marijuana; testing'),
                 'SB 1057': ('https://apps.azleg.gov/BillStatus/BillOverview/2', 'groundwater; rural areas')}
        rolls = az.rolls_for(2025, 'H', 'u', self.rcs, {}, links)
        link = {r['bill']: r['bill_link'] for r in rolls}
        self.assertEqual(link['HB 2179'], 'https://apps.azleg.gov/BillStatus/BillOverview/1')
        self.assertIsNone(link['SB 1057'])
        self.assertIsNone(az.rolls_for(2024, 'H', 'u', self.rcs, {}, links)[0]['bill_link'])

    def test_count_mismatch_skipped(self):
        rcs = [dict(r) for r in self.rcs]
        rc = by_bill(rcs, 'SB 1105')[0]
        rc['lists'] = [('AYES', 57, rc['lists'][0][2])] + rc['lists'][1:]
        rolls = az.rolls_for(2025, 'H', 'u', rcs, {})
        self.assertNotIn('SB 1105', {r['bill'] for r in rolls})
        self.assertTrue(any('SB 1105' in s and 'AYES 57 but 56 names' in s for s in az.SKIPPED))

    def test_cut_short_roll_call_is_not_complete(self):
        rc = by_bill(self.rcs, 'HB 2092')[0]  # the excerpt ends inside its AYES list
        self.assertNotEqual(rc['lists'][0][1], len(rc['lists'][0][2]))


class TestSenateJournal(unittest.TestCase):
    def setUp(self):
        az.SKIPPED.clear()
        self.rcs = az.journal_rolls(text('senate_2025.txt'))

    def test_noes_and_blank_lines(self):
        rc = by_bill(self.rcs, 'SB 1230')[0]  # the Senate leaves blank lines between AYES, NOES and NOT VOTING
        self.assertEqual([(h, c, len(n)) for h, c, n in rc['lists']], [('AYES', 23, 23), ('NOES', 6, 6), ('NOT VOTING', 1, 1)])
        self.assertTrue(rc['note'].startswith('(Sections 36-2817 and 36-2822 of Senate Bill 1230 passed'))

    def test_rolls(self):
        people = {}
        rolls = az.rolls_for(2025, 'S', 'u', self.rcs, people)
        self.assertEqual(sorted(r['bill'] for r in rolls), ['HB 2179', 'SB 1105', 'SB 1230', 'SB 1713'])
        f = [r for r in rolls if r['bill'] == 'SB 1713'][0]
        self.assertEqual((f['date'], f['passed'], f['passage']), ('2025-03-13', False, True))
        self.assertEqual(f['tally'], {'yea': 18, 'nay': 9, 'not_voting': 3})
        self.assertIn(('S57-petersen', 'Nay'), f['votes'])
        self.assertEqual(people['S57-petersen']['role'], 'Sen')
        self.assertIn('S57-gabaldon', people)

    def test_page_break_between_title_and_votes(self):
        rcs = az.journal_rolls(text('senate_2018.txt'))
        self.assertEqual([(r['bill'], r['date'], r['page']) for r in rcs], [('SB 1282', '2018-03-07', '188')])
        rolls = az.rolls_for(2018, 'S', 'u', rcs, {})
        self.assertEqual(len(rolls[0]['votes']), 30)
        self.assertIn(('S53-yarbrough', 'Yea'), rolls[0]['votes'])


class TestOtherYears(unittest.TestCase):
    def setUp(self):
        az.SKIPPED.clear()

    def test_remote_markers_and_page_break_inside_roll_call(self):
        rc = by_bill(az.journal_rolls(text('house_2021.txt')), 'HB 2020')[0]
        self.assertEqual([(h, c, len(n)) for h, c, n in rc['lists']], [('AYES', 41, 41), ('NAYS', 17, 17), ('NOT VOTING', 2, 2)])
        self.assertIn('Salman', rc['lists'][0][2])
        self.assertIn('Dalessandro', rc['lists'][0][2])
        self.assertFalse(any('*' in n for _, _, ns in rc['lists'] for n in ns))

    def test_2020_asterisks_resolution_and_two_notes(self):
        rcs = az.journal_rolls(text('house_2020.txt'))
        hcr = by_bill(rcs, 'HCR 2045')[0]
        self.assertEqual(hcr['title'], 'A Concurrent Resolution enacting and ordering the submission to the people of '
                                       'a measure relating to medical marijuana.')
        hb = by_bill(rcs, 'HB 2784')[0]
        self.assertTrue(hb['note'].startswith('(Requirement for Enactment Initiative Referendum of Section 3) (House Bill'))
        sb = by_bill(rcs, 'SB 1010')[0]
        self.assertEqual((sb['date'], sb['page']), ('2020-05-19', '294'))
        self.assertIn('Shah', sb['lists'][0][2])
        rolls = az.rolls_for(2020, 'H', 'u', rcs, {})
        self.assertEqual([r['bill'] for r in rolls], ['SB 1010'])  # the others have no page head (excerpt) and no date
        self.assertEqual(rolls[0]['passed'], False)
        self.assertTrue(any('HB 2784' in s and 'no date' in s for s in az.SKIPPED))

    def test_clerk_count_differs_from_names(self):
        # June 25, 2021: the journal prints "AYES 56" over 55 names for SB 1833 and SB 1834; nothing is guessed
        rcs = az.journal_rolls(text('house_2021_june.txt'))
        sb = by_bill(rcs, 'SB 1833')[0]
        self.assertEqual(sb['substitute'], 'Substituted for HB 2902')
        self.assertEqual([(h, c, len(n)) for h, c, n in sb['lists']], [('AYES', 56, 55), ('NOT VOTING', 4, 4)])
        for r in rcs:
            r['date'] = '2021-06-25'  # the excerpt starts inside a page, so give it the date of its page head
        self.assertEqual(az.rolls_for(2021, 'H', 'u', rcs, {}), [])
        self.assertTrue(any('SB 1833' in s and 'AYES 56 but 55 names' in s for s in az.SKIPPED))

    def test_session_of(self):
        rc = {'session': ('Special', 'First', '2021-06-15', '2021-06-17'), 'date': '2021-06-16'}
        self.assertEqual(az.session_of(rc, 2021), ('2021 First Special Session', None))
        rc['date'] = '2021-06-25'
        self.assertIn('outside', az.session_of(rc, 2021)[1])
        self.assertEqual(az.session_of({'session': None, 'date': '2021-02-01'}, 2021), ('2021 Regular Session', None))
        self.assertIn('no dates', az.session_of({'session': ('Special', 'First', None, None), 'date': 'x'}, 2021)[1])

    def test_person(self):
        self.assertEqual(az.person('Farnsworth D (16)', 'S', 2019),
                         ('S54-farnsworth-d-16', {'name': 'Farnsworth D (16)', 'last_name': 'Farnsworth D', 'party': None,
                                                  'district': None, 'role': 'Sen'}))
        self.assertEqual(az.person('President Fann', 'S', 2022)[0], 'S55-fann')

    def test_record(self):
        people = {}
        rolls = az.rolls_for(2025, 'H', 'u', az.journal_rolls(text('house_2025.txt')), people)
        rec = az.record(rolls, people)
        self.assertEqual(rec['state'], 'AZ')
        self.assertEqual(rec['sessions'][0]['session_name'], '2025 Regular Session')
        self.assertTrue(all(r['state_link'] == 'u' for r in rec['roll_calls']))


if __name__ == '__main__':
    unittest.main()
