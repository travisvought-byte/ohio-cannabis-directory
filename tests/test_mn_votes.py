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
