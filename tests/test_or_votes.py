import unittest
from datetime import date
from pathlib import Path

from pipeline import or_votes as o
from pipeline import votes_common as vc

FIX = Path(__file__).parent / 'fixtures' / 'or'


class TestOregon(unittest.TestCase):
    def setUp(self):
        o.SKIPPED.clear()
        o.UNMAPPED.clear()

    def test_sessions(self):
        page = ('<a href="/liz/2015R1/2015-01-12">x</a><a href="/liz/2017R1/2017-01-09">x</a>'
                '<a href="/liz/2017I1/2017-07-11">x</a><a href="/liz/2020S3/2020-12-21">x</a><a href="/liz/2020R1/2020-02-03">x</a>')
        got = o.sessions(page, date(2026, 12, 13))
        self.assertEqual([s[0] for s in got], ['2020S3', '2020R1', '2017R1'])
        self.assertEqual(o.session_name(2020, 'S', 3), '2020 3rd Special Session')
        self.assertEqual(o.session_name(2021, 'R', 1), '2021 Regular Session')

    def test_listing(self):
        self.assertEqual(o.groups((FIX / 'listing.html').read_text())[0],
                         'https://olis.oregonlegislature.gov/liz/2021R1/Measures/MeasureGroupedListing?prefix=HB&measureGroup=30')
        ms = o.measures((FIX / 'grouped.html').read_text())
        self.assertEqual([m[1] for m in ms], ['HB 3000', 'HB 3002'])
        self.assertEqual([m[1] for m in ms if vc.CANNABIS.search(m[2])], ['HB 3000'])

    def test_history_and_votes(self):
        acts = o.floor_actions((FIX / 'history_hb3000_2021.html').read_text())
        self.assertEqual([(a['chamber'], a['vote_id']) for a in acts], [('H', '532283'), ('S', '534104'), ('H', '534624')])
        self.assertEqual(o.tally_of(acts[1]['text']), {'yea': 24, 'nay': 3, 'excused': 3})
        people = {}
        r = o.roll_for(('2021R1', 2021, 'R', 1), 'HB3000', 'HB 3000', 'd', acts[0],
                       (FIX / 'votes_532283.html').read_text(), people)
        self.assertEqual((r['date'], r['chamber'], r['passage'], r['passed']), ('2021-06-21', 'H', True, True))
        self.assertEqual(len(r['votes']), 59)
        self.assertIn(('H2021-prusak', 'Excused'), r['votes'])
        self.assertEqual(people['H2021-smith-warner']['role'], 'Rep')

    def test_mismatch_skipped(self):
        acts = o.floor_actions((FIX / 'history_hb3000_2021.html').read_text())
        # the Senate action's tally (24-3, 3 excused) cannot match the House member list
        self.assertIsNone(o.roll_for(('2021R1', 2021, 'R', 1), 'HB3000', 'HB 3000', 'd', acts[1],
                                     (FIX / 'votes_532283.html').read_text(), {}))
        self.assertEqual(len(o.SKIPPED), 1)

    def test_tally_lower_case(self):
        self.assertEqual(o.tally_of('Passed. Ayes, 22; nays, 8--Baertschiger Jr., Boquist. Excused, 1--Kruse.'),
                         {'yea': 22, 'nay': 8, 'excused': 1})

    def test_passage_words(self):
        self.assertFalse(o.is_passage('Motion to refer to Rules failed. Ayes, 10; Nays, 20.'))
        self.assertIsNone(o.result_of('Motion to substitute minority report. Ayes, 10'))


if __name__ == '__main__':
    unittest.main()
