"""Montana votes (pipeline/mt_votes.py), on rows trimmed from real answers: the LAWS 2019 House vote report
(archive.legmt.gov/bills/2019/REPORTS/housevotes.csv), the Bill Explorer API's legislators, bill search, floor votes and
executive actions for HB 49 (2025). The AllBillsStatus.csv rows are made up in the report's layout."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.mt_votes as mt  # noqa: E402
import vote_pages  # noqa: E402

STATUS_CSV = ('"BILLTYPE","BILLNUMBER","DRAFTNUMBER","REQUEST_DATE","SPONSOR","REQUESTER","PARTYDIST","ACTIONDESCRIPTION",'
              '"ACTIONDATE","SHORTTITLE","COMMITTEENAME","HEARINGROOM","HEARINGTIME"\n'
              '"HB","1","LC0001","","Sponsor A","","","Chapter Number Assigned","","Feed Bill to fund 66th Legislative session","","",""\n'
              '"HB","381","LC9999","","Sponsor B","","","Chapter Number Assigned","","Revise THC limit in industrial hemp","","",""\n')
HOUSE_CSV = ('"BILL","DESCRIPTION","VOTE_DATE","VOTE_SEQ","VOTE","LEG_L_NM","LEG_F_NM","DIST","PARTY"\n'
             '"HB 1","(H) 2nd Reading Passed","1/10/2019","H31","Y","Abbott","Kim","H83","D"\n'
             '"HB 381","(H) 2nd Reading Passed","2/25/2019","H646","Y","Abbott","Kim","H83","D"\n'
             '"HB 381","(H) 2nd Reading Passed","2/25/2019","H646","A","Brown","Zach","H63","D"\n'
             '"HB 381","(H) 2nd Reading Passed","2/25/2019","H646","Y","Anderson","Fred","H20","R"\n'
             '"HB 381","(H) 3rd Reading Passed","2/26/2019","H708","Y","Abbott","Kim","H83","D"\n'
             '"HB 381","(H) 3rd Reading Passed","2/26/2019","H708","E","Brown","Zach","H63","D"\n'
             '"HB 381","(H) 3rd Reading Passed","2/26/2019","H708","N","Anderson","Fred","H20","R"\n')
LEGISLATORS = [
    {'id': 4, 'chamber': 'HOUSE', 'firstName': 'Frank', 'middleName': None, 'lastName': 'Smith', 'nameSuffix': None,
     'district': {'chamber': 'HOUSE', 'id': 31, 'name': 'HOUSE DISTRICT 31', 'number': 31},
     'politicalParty': {'code': 'D', 'id': 2, 'name': 'Democrat'}, 'legislature': {'id': 2, 'ordinals': '69'}},
    {'id': 71, 'chamber': 'HOUSE', 'firstName': 'Lee', 'middleName': None, 'lastName': 'Deming', 'nameSuffix': None,
     'district': {'chamber': 'HOUSE', 'id': 54, 'name': 'HOUSE DISTRICT 54', 'number': 54},
     'politicalParty': {'code': 'R', 'id': 6, 'name': 'Republican'}, 'legislature': {'id': 3, 'ordinals': '70'}},
]
SESSIONS = [
    {'id': 2, 'ordinals': '20251', 'startDate': '2025-01-06T00:00:00', 'type': 'REGULAR', 'active': False},
    {'id': 3, 'ordinals': '20271', 'startDate': '2027-01-04T07:00:00', 'type': 'REGULAR', 'active': True},
]
SEARCH = [
    {'id': 1, 'billNumber': 135, 'billType': {'chamber': 'HOUSE', 'code': 'HB'}, 'sessionId': 2,
     'draft': {'draftNumber': 'LC0196', 'shortTitle': 'Create statutes of repose for claims against real estate appraisers'}},
    {'id': 99, 'billNumber': None, 'billType': None, 'sessionId': 2,
     'draft': {'draftNumber': 'LC0093', 'shortTitle': 'Provide an appropriation to distribute local-option marijuana tax'}},
    {'id': 117, 'billNumber': 49, 'billType': {'chamber': 'HOUSE', 'code': 'HB'}, 'sessionId': 2,
     'draft': {'draftNumber': 'LC0209', 'shortTitle': 'Generally revise laws related to synthetic cannabinoids'}},
]


def status(name, result):
    return {'billStatusCode': {'chamber': 'HOUSE', 'name': name}, 'result': result}


FLOOR = [
    {'id': 217, 'amendmentNumber': None, 'dateTime': '2025-01-22T13:58:06', 'motion': 'Do Pass', 'voteMotion': None,
     'systemId': {'chamber': 'HOUSE', 'sequence': 150}, 'billStatus': status('(H) 2nd Reading', 'BILL_PASSED'),
     'legislatorVotes': [{'id': 13646, 'legislatorId': 4, 'voteType': 'YES'}, {'id': 13647, 'legislatorId': 71, 'voteType': 'NO'}]},
    {'id': 258, 'amendmentNumber': None, 'dateTime': '2025-01-23T13:40:00', 'motion': 'Do Pass', 'voteMotion': None,
     'systemId': {'chamber': 'HOUSE', 'sequence': 170}, 'billStatus': status('(H) 3rd Reading', 'BILL_PASSED'),
     'legislatorVotes': [{'id': 13700, 'legislatorId': 4, 'voteType': 'YES'}, {'id': 13701, 'legislatorId': 500, 'voteType': 'EXCUSED'}]},
]
COMMITTEE = [
    {'id': 250, 'amendmentId': None, 'billId': 117, 'motion': 'do_pass', 'voteTime': '2025-01-20T11:25:06',
     'standingCommitteeMeeting': {'meetingTime': '2025-01-20T08:00:00', 'standingCommittee': {
         'chamber': 'HOUSE', 'committeeDetails': {'committeeCode': {'code': 'JUH', 'name': '(H) Judiciary'}}}},
     'legislatorVotes': [{'committeeVote': 'YES', 'id': 4425, 'membership': {'legislatorId': 71}},
                         {'committeeVote': 'YES_BY_PROXY', 'id': 4426, 'membership': {'legislatorId': 4}}]},
]
API_VOTES = 'https://api.legmt.gov/bills/v1/votes/findByBillId?billId=117'
API_EXEC = 'https://api.legmt.gov/committees/v1/executiveActions/findByBillId?billId=117'
ARCHIVE_SRC = 'https://archive.legmt.gov/bills/2019/REPORTS/housevotes.csv'


class MontanaVotes(unittest.TestCase):
    def record(self):
        people, rolls = {}, []
        picked = mt.archive_bills(mt.read_csv(STATUS_CSV.encode('latin-1')))
        rolls += mt.archive_rolls(mt.read_csv(HOUSE_CSV.encode('latin-1')), 'H', 2019, picked, people, ARCHIVE_SRC)
        legislators = mt.legislator_people(LEGISLATORS)
        sess = mt.pick_sessions(SESSIONS, today=date(2026, 12, 13))[0]
        bill = mt.api_cannabis_bills(SEARCH, sess['id'])[0]
        name, year = mt.session_name(sess), int(sess['startDate'][:4])
        rolls += mt.api_floor_rolls(FLOOR, bill, name, year, legislators, people, API_VOTES)
        rolls += mt.api_committee_rolls(COMMITTEE, bill, name, year, legislators, people, API_EXEC)
        return mt.record(rolls, people)

    def test_pick(self):
        self.assertEqual(list(mt.archive_bills(mt.read_csv(STATUS_CSV.encode()))), ['HB 381'])
        self.assertEqual([s['id'] for s in mt.pick_sessions(SESSIONS, today=date(2026, 12, 13))], [2])
        self.assertEqual([mt.api_bill_number(b) for b in mt.api_cannabis_bills(SEARCH, 2)], ['HB 49'])  # the LC draft has no number

    def test_record(self):
        rec = self.record()
        self.assertEqual(sorted(b['bill_number'] for b in rec['bills']), ['HB 381', 'HB 49'])
        hb381 = next(b for b in rec['bills'] if b['bill_number'] == 'HB 381')
        self.assertEqual(hb381['state_link'], 'https://archive.legmt.gov/bills/2019/billhtml/HB0381.htm')
        self.assertEqual(hb381['session_name'], '2019 Regular Session')
        hb49 = next(b for b in rec['bills'] if b['bill_number'] == 'HB 49')
        self.assertIsNone(hb49['state_link'])
        self.assertEqual(hb49['session_name'], '2025 Regular Session')
        self.assertEqual(len(rec['roll_calls']), 5)
        by = {(r['bill_number'], r['date'], r['desc']): r for r in rec['roll_calls']}
        second = by[('HB 381', '2019-02-25', 'Floor vote: (H) 2nd Reading Passed')]
        self.assertFalse(second['is_passage'])
        self.assertEqual((second['yea'], second['absent']), (2, 1))
        third = by[('HB 381', '2019-02-26', 'Floor vote: (H) 3rd Reading Passed')]
        self.assertTrue(third['is_passage'])
        self.assertTrue(third['passed'])
        self.assertEqual((third['yea'], third['nay'], third['excused']), (1, 1, 1))
        self.assertEqual(third['state_link'], ARCHIVE_SRC)
        api3 = by[('HB 49', '2025-01-23', 'Floor vote: (H) 3rd Reading: Do Pass')]
        self.assertTrue(api3['is_passage'])
        self.assertEqual([v['vote_text'] for v in api3['votes']], ['Yea', 'Excused'])
        self.assertFalse(by[('HB 49', '2025-01-22', 'Floor vote: (H) 2nd Reading: Do Pass')]['is_passage'])
        comm = by[('HB 49', '2025-01-20', 'Committee vote ((H) Judiciary): do pass')]
        self.assertFalse(comm['is_passage'])
        self.assertEqual(comm['yea'], 2)
        self.assertEqual(comm['state_link'], API_EXEC)
        kim = rec['people']['MT-H-abbott-kim-h83']
        self.assertEqual((kim['name'], kim['party'], kim['district']), ('Kim Abbott', 'D', 'House District 83'))
        smith = rec['people']['MT-L4']
        self.assertEqual((smith['name'], smith['party'], smith['district'], smith['role']), ('Frank Smith', 'D', 'House District 31', 'Rep'))
        unknown = rec['people']['MT-L500']  # not in the legislator list: nothing invented
        self.assertEqual((unknown['party'], unknown['district']), (None, None))
        self.assertEqual(mt.UNMAPPED, set())

    def test_passage_rules(self):
        self.assertTrue(mt.is_passage('(S) 3rd Reading Conference Committee Report Adopted'))
        self.assertTrue(mt.is_passage('(H) 3rd Reading Failed'))
        self.assertFalse(mt.is_passage("(H) 3rd Reading Governor's Proposed Amendments Adopted"))
        self.assertFalse(mt.is_passage('(H) 2nd Reading Motion to Amend Carried'))
        self.assertIs(mt.passed_from('(H) 2nd Reading Not Passed'), False)

    def test_page(self):
        html = vote_pages.state_body('MT', 'Montana', self.record())
        self.assertIn('Kim Abbott', html)
        self.assertIn('synthetic cannabinoids', html)


if __name__ == '__main__':
    unittest.main()
