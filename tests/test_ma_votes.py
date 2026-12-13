"""Massachusetts votes from the General Court's open API (pipeline/ma_votes.py), on answers shaped like the real ones
(192nd General Court, S2801 and Senate roll calls 143 and 146, read from malegislature.gov/api on December 13, 2026),
trimmed to a few members, with a made-up passage action and committee vote in the documented layout."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ma_votes as ma  # noqa: E402
from pipeline import votes_common as vc  # noqa: E402
import vote_pages  # noqa: E402


def member(code):
    return {'GeneralCourtNumber': 192, 'MemberCode': code, 'Details': f'https://malegislature.gov/api/GeneralCourts/192/LegislativeMembers/{code}'}


DOCS = [{'BillNumber': 'S2801', 'DocketNumber': None, 'Title': 'An Act relative to equity in the cannabis industry', 'GeneralCourtNumber': 192,
         'IsDocketBookOnly': False},
        {'BillNumber': None, 'DocketNumber': 'SD100', 'Title': 'An Act on marijuana', 'GeneralCourtNumber': 192, 'IsDocketBookOnly': True},
        {'BillNumber': 'S10', 'Title': 'An Act relative to bridges', 'GeneralCourtNumber': 192, 'IsDocketBookOnly': False}]
DOC = {'Title': 'An Act relative to equity in the cannabis industry', 'BillNumber': 'S2801', 'GeneralCourtNumber': 192,
       'RollCalls': [{'GeneralCourtNumber': 192, 'Branch': 'Senate', 'RollCallNumber': 143},
                     {'GeneralCourtNumber': 192, 'Branch': 'Senate', 'RollCallNumber': 146}],
       'CommitteeRecommendations': [{'Action': 'Ought to pass', 'Committee': {'CommitteeCode': 'J10', 'GeneralCourtNumber': 192},
                                     'Votes': [{'Date': '2022-02-10T00:00:00', 'Question': 'Ought to pass',
                                                'Vote': [{'Favorable': [member('BET0')], 'Adverse': [member('A_G0')],
                                                          'ReserveRight': [member('MOM0')], 'NoVoteRecorded': []}]}]}]}
HISTORY = [{'Date': '2022-04-07T15:10:35.7466667', 'Branch': 'Senate',
            'Action': 'Amendment #20 (Tarr) rejected -see Roll Call #143 (Yeas 3 to Nays 36)', 'IsStricken': False},
           {'Date': '2022-04-07T17:02:00', 'Branch': 'Senate',
            'Action': 'Passed to be engrossed -see Roll Call #146 (Yeas 37 to Nays 3)', 'IsStricken': False}]
ROLL_143 = {'GeneralCourtNumber': 192, 'Branch': 'Senate', 'QuestionMotion': None, 'RollCallNumber': 143,
            'Yeas': [member('BET0')], 'Nays': [member('A_G0'), member('JJC0')], 'Absent': [member('MJB0')]}
ROLL_146 = {'GeneralCourtNumber': 192, 'Branch': 'Senate', 'QuestionMotion': None, 'RollCallNumber': 146,
            'Yeas': [member('BET0'), member('A_G0')], 'Nays': [member('JJC0')], 'Absent': []}
MEMBER = {'Name': 'Jo Q. Public', 'GeneralCourtNumber': 192, 'Branch': 'Senate', 'MemberCode': 'BET0', 'District': 'First Middlesex',
          'Party': 'Democrat', 'LeadershipPosition': None}


class MassachusettsVotes(unittest.TestCase):
    def record(self):
        bills = ma.cannabis_documents(DOCS)
        self.assertEqual(bills, {'S2801': 'An Act relative to equity in the cannabis industry'})
        url = 'https://malegislature.gov/api/GeneralCourts/192/Documents/S2801'
        rolls = ma.committee_rolls(192, 'S2801', bills['S2801'], DOC, url, {'J10': 'Joint Committee on Cannabis Policy'})
        cites = ma.citations(HISTORY)
        for n, roll in ((143, ROLL_143), (146, ROLL_146)):
            src = f'https://malegislature.gov/api/GeneralCourts/192/Branches/Senate/RollCalls/{n}'
            rolls.append(ma.floor_roll(192, 'S2801', bills['S2801'], 'Senate', n, cites[('Senate', n)], roll, src))
        people = {'BET0': ma.person(MEMBER)}
        return vc.build_record('MA', rolls, people, {'name': 'MA', 'url': ma.API, 'note': 'test'},
                               {'vote_codes': ma.VOTE_CODES, 'passage': ma.PASSAGE_RULE})

    def test_helpers(self):
        self.assertEqual(ma.court_years(192), (2021, 2022))
        self.assertEqual(ma.court_of(2026), 194)
        self.assertEqual(ma.court_of(2017), 190)
        self.assertEqual(ma.citations(HISTORY)[('Senate', 143)]['tally'], {'yea': 3, 'nay': 36})

    def test_record(self):
        rec = self.record()
        self.assertEqual(len(rec['roll_calls']), 3)
        by_motion = {r['desc']: r for r in rec['roll_calls']}
        amend = next(r for d, r in by_motion.items() if 'Amendment #20' in d)
        passed = next(r for d, r in by_motion.items() if 'engrossed' in d)
        comm = next(r for d, r in by_motion.items() if d.startswith('Committee'))
        self.assertFalse(amend['is_passage'])
        self.assertTrue(passed['is_passage'])
        self.assertFalse(comm['is_passage'])
        self.assertEqual((amend['date'], amend['yea'], amend['nay'], amend['absent']), ('2022-04-07', 1, 2, 1))
        self.assertEqual(amend['printed_tally'], {'yea': 3, 'nay': 36})
        self.assertEqual((comm['chamber'], comm['yea'], comm['nay'], comm['abstain']), ('J', 1, 1, 1))
        self.assertIn('Joint Committee on Cannabis Policy', comm['desc'])
        self.assertEqual(rec['bills'][0]['state_link'], 'https://malegislature.gov/Bills/192/S2801')
        p = rec['people']['MA-BET0']
        self.assertEqual((p['name'], p['party'], p['district'], p['role']), ('Jo Q. Public', 'Democrat', 'First Middlesex', 'Sen'))
        self.assertEqual(rec['sessions'][0]['session_name'], '192nd General Court (2021-2022)')

    def test_page(self):
        html = vote_pages.state_body('MA', 'Massachusetts', self.record())
        self.assertIn('Jo Q. Public', html)
        self.assertIn('malegislature.gov', html)


if __name__ == '__main__':
    unittest.main()
