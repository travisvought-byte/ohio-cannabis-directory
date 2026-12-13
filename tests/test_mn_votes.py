import unittest
from pathlib import Path

from pipeline import mn_votes as mn

FIX = Path(__file__).parent / 'fixtures' / 'mn'


class TestDetails(unittest.TestCase):
    def setUp(self):
        mn.SKIPPED.clear()
        self.page = (FIX / 'details.html').read_text(encoding='utf-8')

    def test_panels(self):
        rcs = mn.details(self.page)
        self.assertEqual(len(rcs), 2)
        a = rcs[0]
        self.assertEqual((a['yeas'], a['nays'], a['date'], a['journal_page']), (130, 0, '2023-04-24', '6802'))
        self.assertEqual(a['amendment'], ['H0100A111', 'Robbins'])
        self.assertEqual(len(a['yes']), 130)
        self.assertIn('Anderson, P. E.', a['yes'])
        self.assertIn('Pérez-Vega', a['yes'])
        self.assertEqual(a['no'], [])

    def test_rolls(self):
        people = {}
        info = {'ShortDescription': 'Cannabis finance and policy bill.', 'SessionNumber': 0, 'LegislativeYear': 93}
        rolls = mn.rolls_for(300, '2023-2024 Regular Session', 2023, 2024, 'HF0100', info, self.page, people, 'u')
        self.assertEqual(len(rolls), 2)
        self.assertEqual(rolls[0]['bill'], 'HF 100')
        self.assertFalse(rolls[0]['passage'])
        self.assertIn('amendment H0100A111 by Robbins', rolls[0]['motion'])
        self.assertTrue(rolls[1]['passage'])
        self.assertIn('b=House&f=HF0100&ssn=0&y=2023', rolls[0]['bill_link'])
        self.assertEqual(people['H93-anderson-p-e']['last_name'], 'Anderson')

    def test_refuse_to_adopt_is_not_passage(self):
        page = self.page.replace('CALENDAR FOR THE DAY<br>Passage, as amended',
                                 'CONFERENCE COMMITTEE REPORT<br>West motion Refuse to Adopt', 1)
        rolls = mn.rolls_for(300, 'S', 2023, 2024, 'HF0100', {}, page, {}, 'u')
        self.assertFalse(rolls[1]['passage'])

    def test_mismatch_skipped(self):
        page = self.page.replace('>130<', '>131<', 1)
        rolls = mn.rolls_for(300, 'S', 2023, 2024, 'HF0100', {}, page, {}, 'u')
        self.assertEqual(len(rolls), 1)
        self.assertEqual(len(mn.SKIPPED), 1)

    def test_sessions(self):
        page = ('<a href="/Votes/Summary/302">2025 Special Session</a> <a href="/Votes/Summary/300">2023 - 2024 '
                'Regular Session</a>')
        self.assertEqual(mn.sessions(page), [(302, '2025 Special Session', 2025, 2025),
                                              (300, '2023-2024 Regular Session', 2023, 2024)])


if __name__ == '__main__':
    unittest.main()


class TestSenateJournal(unittest.TestCase):
    """senate_journal.txt is real Senate Journal layout text (41st day, May 18, 2025: the names, columns, Rule 40
    lines and page header as pdftotext prints them). The lines before the roll call and the resolution vote after it are
    made up for the test, in the journal's own wording."""

    def setUp(self):
        mn.SKIPPED.clear()
        self.text, self.pages = mn.clean_journal((FIX / 'senate_journal.txt').read_text(encoding='utf-8'))

    def test_headers_removed_and_pages(self):
        self.assertNotIn('JOURNAL OF THE SENATE', self.text)
        self.assertNotIn('​', self.text)
        self.assertEqual([n for _, n in self.pages], ['5419', '5420'])

    def test_rolls(self):
        rcs = mn.senate_rolls(self.text, self.pages)
        self.assertEqual(len(rcs), 2)
        a = rcs[0]
        self.assertEqual((a['bill'], a['yeas'], a['nays'], a['page']), ('SF 2884', 33, 34, '5419'))
        self.assertEqual(a['question'], 'the adoption of the amendment')
        self.assertEqual(len(a['yes']), 33)
        self.assertEqual(len(a['no']), 34)
        self.assertIn('Oumou Verbeten', a['no'])
        self.assertIn('Johnson Stewart', a['no'])
        self.assertNotIn('Coleman and Miller.', a['yes'])
        self.assertIsNone(rcs[1]['bill'])  # a heading stands between the last bill and the resolution vote

    def test_titles(self):
        titles = {}
        mn.titles_in(self.text, titles)
        self.assertEqual(titles['SF 2884'], 'A bill for an act relating to retirement; modifying plans')

    def test_record_rolls_filters_and_checks(self):
        rcs = mn.senate_rolls(self.text, self.pages)
        day = {'file': ('u', '2025-2026 Regular Session', 2025, 2026, '2025-05-18', 0), 'date': '2025-05-18'}
        self.assertEqual(mn.senate_record_rolls(day, rcs, {'SF 2884': 'relating to retirement'}, {}, 'u'), [])
        people = {}
        rolls = mn.senate_record_rolls(day, rcs, {'SF 2884': 'relating to cannabis'}, people, 'u')
        self.assertEqual(len(rolls), 1)
        r = rolls[0]
        self.assertEqual((r['chamber'], r['bill'], r['passage']), ('S', 'SF 2884', False))
        self.assertEqual(r['motion'], 'The adoption of the amendment (Senate Journal page 5419)')
        self.assertIn('b=Senate&f=SF2884&ssn=0&y=2025', r['bill_link'])
        self.assertEqual(people['S2025-oumou-verbeten']['role'], 'Sen')
        rcs[0]['yeas'] = 32
        self.assertEqual(mn.senate_record_rolls(day, rcs, {'SF 2884': 'cannabis'}, {}, 'u'), [])
        self.assertEqual(len(mn.SKIPPED), 1)

    def test_journal_files(self):
        page = ('<a href="/journals//2025-2026/20250518041.pdf">x</a><a href="/journals//2025-2026/2025060901_ss1.pdf">'
                '</a><a href="/journals//2025-2026/2025index.pdf"></a>')
        files = mn.journal_files(page)
        self.assertEqual(files[0], ('https://www.senate.mn/journals/2025-2026/20250518041.pdf',
                                    '2025-2026 Regular Session', 2025, 2026, '2025-05-18', 0))
        self.assertEqual(files[1][1:], ('2025 First Special Session', 2025, 2025, '2025-06-09', 1))
        self.assertEqual(len(files), 2)
