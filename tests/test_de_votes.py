"""Delaware votes from the General Assembly's roll call feed (pipeline/de_votes.py). No network.

tests/fixtures/votes/de_rss_hb73_2019_2020.xml is trimmed from the real feed
legis.delaware.gov/rss/RssFeeds/RollCallsByLegislation?legislationId=47181 (HB 73, 150th General Assembly): one Senate
and one House roll call. The legislation-list rows, member rows and roll call records are made up in the field names
the site's JSON uses (LegislationId, LegislationDisplayCode, LongTitle; ShortName, PersonId, ChamberId,
DistrictNumber; ChamberName, RollCallStatus, YesVoteCount ...)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.de_votes as de  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record  # noqa: E402

FEED = (ROOT / 'tests' / 'fixtures' / 'votes' / 'de_rss_hb73_2019_2020.xml').read_text(encoding='utf-8')
RSS_URL = 'https://legis.delaware.gov/rss/RssFeeds/RollCallsByLegislation?legislationId=47181'

LIST_ROWS = [
    {'LegislationId': 47181, 'LegislationDisplayCode': 'HB 73',
     'LongTitle': 'AN ACT TO AMEND TITLE 16 OF THE DELAWARE CODE RELATING TO MEDICAL MARIJUANA.', 'ShortTitle': '',
     'StatusName': 'Passed By House'},
    {'LegislationId': 47200, 'LegislationDisplayCode': 'SB 5', 'LongTitle': 'AN ACT RELATING TO SCHOOL BUSES.',
     'ShortTitle': 'School buses'},
    {'LegislationId': 47300, 'LegislationDisplayCode': 'HS 1 for HB 110', 'LongTitle': 'AN ACT RELATING TO SENTENCING.',
     'ShortTitle': 'Delaware Marijuana Control Act'},
]
MEMBERS = [
    {'PersonId': 101, 'ShortName': 'Bonini', 'DisplayName': 'Colin R.J. Bonini', 'ChamberId': 1, 'DistrictNumber': 16},
    {'PersonId': 102, 'ShortName': 'Delcollo', 'DisplayName': 'Anthony Delcollo', 'ChamberId': 1, 'DistrictNumber': 7},
    {'PersonId': 201, 'ShortName': 'D. Short', 'DisplayName': 'Daniel B. Short', 'ChamberId': 2, 'DistrictNumber': 39},
]
SENATE_ROLL = {'ChamberName': 'Senate', 'RollCallStatus': 'Passed', 'YesVoteCount': 14, 'NoVoteCount': 5,
               'NotVotingCount': 1, 'AbsentVoteCount': 1}


class DelawareVotes(unittest.TestCase):
    def test_years(self):
        self.assertEqual(de.ga_years(149), (2017, 2018))
        self.assertEqual(de.ga_of(2026), 153)
        self.assertEqual(de.session_name(150), '150th General Assembly (2019-2020)')
        self.assertEqual(de.ordinal(151), '151st')

    def test_list_rows(self):
        rows = de.cannabis_rows(LIST_ROWS)
        self.assertEqual([r['bill'] for r in rows], ['HB 73', 'HS 1 for HB 110'])  # matched on long or short title
        self.assertEqual(rows[0]['status'], 'Passed By House')
        form = de.search_form(150, 2)
        self.assertEqual((form['selectedGA[0]'], form['page'], form['pageSize']), (150, 2, 20))
        self.assertNotIn('5', [v for k, v in form.items() if k.startswith('selectedLegislationTypeId')])

    def test_feed(self):
        items = de.parse_rss(FEED)
        self.assertEqual(len(items), 2)
        senate, house = items
        self.assertEqual((senate['id'], senate['date']), ('41353', '2020-01-16'))
        self.assertEqual(len(senate['votes']), 21)
        self.assertEqual(senate['votes'][0], ('Bonini', 'A'))
        self.assertIn(('Delcollo', 'X'), senate['votes'])
        self.assertEqual(house['date'], '2019-04-11')
        self.assertEqual(len(house['votes']), 41)
        self.assertIn(('D. Short', 'Y'), house['votes'])

    def test_chamber(self):
        members = de.member_index(MEMBERS)
        senate, house = de.parse_rss(FEED)
        sv = [(n, de.VOTE_CODES[c]) for n, c in senate['votes']]
        hv = [(n, de.VOTE_CODES[c]) for n, c in house['votes']]
        self.assertEqual(de.chamber_of(sv, members, SENATE_ROLL), ('S', 'roll call record'))
        self.assertEqual(de.chamber_of(sv, {}, None), ('S', 'number of seats'))
        self.assertEqual(de.chamber_of(hv, {}, None), ('H', 'number of seats'))

    def test_counts_check(self):
        senate = de.parse_rss(FEED)[0]
        sv = [(n, de.VOTE_CODES[c]) for n, c in senate['votes']]
        self.assertIsNone(de.check_counts(sv, SENATE_ROLL))
        self.assertIn('differ', de.check_counts(sv, dict(SENATE_ROLL, YesVoteCount=15)))

    def test_report_motion(self):
        self.assertEqual(de.report_motion('House of Representatives\nHB 73\nVote requirement: SM\nLong Title: AN ACT')[1], True)
        self.assertEqual(de.report_motion('Motion: Veto Override\nLong Title: AN ACT'), ('Veto Override', True))
        self.assertEqual(de.report_motion('Motion: Other\nReason Taken: motion to suspend\nrules\nLong Title: X'),
                         ('motion to suspend rules', False))
        self.assertEqual(de.report_motion('garbled'), (None, None))

    def record(self, rescind=False):
        bill = de.cannabis_rows(LIST_ROWS)[0]
        items = de.parse_rss(FEED)
        info = {'41353': dict(SENATE_ROLL, RollCallStatus='Rescinded' if rescind else 'Passed')}
        motions = {'41353': de.report_motion('Vote requirement: SM\nLong Title: AN ACT'),
                   '40568': de.report_motion('Motion: Other\nReason Taken: motion to lift from the table\nLong Title: X')}
        rolls, people, problems = de.to_rolls(items, bill, 150, de.member_index(MEMBERS), info, motions, RSS_URL)
        rec = build_record('DE', rolls, people, {'name': 'DE', 'url': de.BASE, 'note': 'test'},
                           {'vote_codes': 'test', 'passage': 'test'})
        return rec, problems

    def test_record(self):
        rec, problems = self.record()
        self.assertEqual(problems, [])
        self.assertEqual(len(rec['bills']), 1)
        self.assertEqual(rec['bills'][0]['state_link'], 'https://legis.delaware.gov/BillDetail?legislationId=47181')
        self.assertEqual(len(rec['roll_calls']), 2)
        senate = next(r for r in rec['roll_calls'] if r['chamber'] == 'S')
        house = next(r for r in rec['roll_calls'] if r['chamber'] == 'H')
        self.assertTrue(senate['is_passage'])
        self.assertFalse(house['is_passage'])
        self.assertEqual((senate['yea'], senate['nay'], senate['absent'], senate['nv']), (14, 5, 1, 1))
        self.assertEqual(senate['vote_result'], 'Passed')
        self.assertEqual(senate['state_link'], RSS_URL)
        self.assertTrue(all(v['vote_text'] in VOTE_TEXTS for r in rec['roll_calls'] for v in r['votes']))
        bonini = rec['people']['DE-p101']
        self.assertEqual((bonini['name'], bonini['district'], bonini['party'], bonini['role']), ('Colin R.J. Bonini', '16', None, 'Sen'))
        self.assertEqual(rec['people']['DE-p201']['name'], 'Daniel B. Short')
        self.assertIn('DE-S-brown', rec['people'])  # not on the member list: chamber + short name
        self.assertEqual(rec['sessions'][0]['year_start'], 2019)

    def test_rescinded_dropped(self):
        rec, problems = self.record(rescind=True)
        self.assertEqual(len(rec['roll_calls']), 1)
        self.assertEqual(problems, [('41353', 'rescinded')])

    def test_page(self):
        html = vote_pages.state_body('DE', 'Delaware', self.record()[0])
        self.assertIn('MEDICAL MARIJUANA', html)
        self.assertIn('legis.delaware.gov', html)


if __name__ == '__main__':
    unittest.main()
