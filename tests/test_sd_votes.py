"""South Dakota votes from the Legislature's own API (pipeline/sd_votes.py), on rows trimmed from real API answers:
/api/Sessions, /api/Bills/Session/44, /api/SessionMembers/Session/44, /api/Bills/ActionLog/22245 and 22434, and
/api/Votes/69944 (the floor vote's roll call is made up in the same layout)."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.sd_votes as sd  # noqa: E402
import vote_pages  # noqa: E402

SESSIONS = [
    {'SessionId': 174, 'Year': '2027', 'SpecialSession': False, 'YearString': '2027', 'StartDate': '2027-01-12T00:00:00-06:00'},
    {'SessionId': 173, 'Year': '2025s', 'SpecialSession': True, 'YearString': '2025 First Special Session',
     'StartDate': '2025-09-23T00:00:00-05:00'},
    {'SessionId': 44, 'Year': '2021', 'SpecialSession': False, 'YearString': '2021', 'StartDate': '2021-01-12T00:00:00-06:00'},
    {'SessionId': 24, 'Year': '2016', 'SpecialSession': False, 'YearString': '2016', 'StartDate': '2016-01-12T00:00:00-06:00'},
]
BILLS = [
    {'BillId': 21881, 'BillType': 'HB', 'BillNumber': '1001', 'Year': '2021',
     'Title': 'correct technical errors in statutory cross-references regarding insurance.'},
    {'BillId': 22245, 'BillType': 'HB', 'BillNumber': '1225', 'Year': '2021',
     'Title': 'establish provisions concerning the sale of adult-use retail marijuana.'},
]
MEMBERS = [
    {'PersonId': 320, 'SessionId': 44, 'SessionMemberId': 1766, 'MemberId': 844, 'MemberType': 'H', 'MemberTypeLong': 'Representative',
     'Name': 'Anderson, David L.', 'FirstName': 'David', 'LastName': 'Anderson', 'District': '16', 'Politics': 'R',
     'PartyName': 'Republican', 'UniqueName': 'Anderson'},
    {'PersonId': 341, 'SessionId': 44, 'SessionMemberId': 1769, 'MemberId': 870, 'MemberType': 'H', 'MemberTypeLong': 'Representative',
     'Name': 'Beal, Arch', 'FirstName': 'Arch', 'LastName': 'Beal', 'District': '12', 'Politics': 'R', 'PartyName': 'Republican'},
    {'PersonId': 350, 'SessionId': 44, 'SessionMemberId': 1793, 'MemberId': 879, 'MemberType': 'H', 'MemberTypeLong': 'Representative',
     'Name': 'Gosch, Spencer', 'FirstName': 'Spencer', 'LastName': 'Gosch', 'District': '23', 'Politics': 'R', 'PartyName': 'Republican'},
]
HOUSE = {'Name': 'House of Representatives', 'FullName': 'House of Representatives', 'Body': 'H', 'FullBody': True, 'ActionCommitteeId': 492}
STATE_AFFAIRS = {'Name': 'State Affairs', 'FullName': 'House State Affairs', 'Body': 'H', 'FullBody': False, 'ActionCommitteeId': 498}
ACTIONS = [
    {'ActionId': 46, 'StatusText': 'First Reading House', 'Description': 'First Reading House', 'ActionCommittee': HOUSE,
     'ConferenceCommittee': None, 'ActionDate': '2021-02-03T14:00:00-06:00', 'Result': 'N', 'Vote': None},
    {'ActionId': 28, 'StatusText': 'Deferred to the 41st legislative day', 'Description': 'Defer to the 41st legislative day',
     'ActionCommittee': STATE_AFFAIRS, 'ConferenceCommittee': None, 'ActionDate': '2021-02-24T06:30:00-06:00', 'Result': 'P',
     'Vote': {'VoteId': 69944, 'Yeas': 11, 'Nays': 1, 'Excused': 1, 'Absent': 0, 'Present': 0, 'PresidentVote': None}},
    {'ActionId': 90, 'StatusText': 'Do Pass Amended', 'Description': 'Do Pass as amended', 'ActionCommittee': HOUSE,
     'ConferenceCommittee': None, 'ActionDate': '2021-03-01T14:00:00-06:00', 'Result': 'P',
     'Vote': {'VoteId': 99999, 'Yeas': 2, 'Nays': 0, 'Excused': 0, 'Absent': 0, 'Present': 0, 'PresidentVote': None}},
]
COMMITTEE_VOTE = {
    'VoteId': 69944, 'SessionId': 44, 'Yeas': 11, 'Nays': 1, 'Excused': 1, 'Absent': 0, 'Present': 0, 'NotVoting': 0,
    'RollCalls': [
        {'FirstName': 'David', 'LastName': 'Anderson', 'SessionMemberId': 1766, 'UniqueName': 'Anderson', 'Vote': 1, 'Vote1': 'Yea'},
        {'FirstName': 'Arch', 'LastName': 'Beal', 'SessionMemberId': 1769, 'UniqueName': 'Beal', 'Vote': 2, 'Vote1': 'Excused'},
        {'FirstName': 'Spencer', 'LastName': 'Gosch', 'SessionMemberId': 1793, 'UniqueName': 'Gosch', 'Vote': 3, 'Vote1': 'Nay'},
    ]}
FLOOR_VOTE = {
    'VoteId': 99999, 'SessionId': 44, 'Yeas': 2, 'Nays': 0,
    'RollCalls': [
        {'FirstName': 'David', 'LastName': 'Anderson', 'SessionMemberId': 1766, 'Vote1': 'Yea'},
        {'FirstName': 'Pat', 'LastName': 'Roe', 'SessionMemberId': 5555, 'Vote1': 'Not Voting'},
    ]}


class SouthDakotaVotes(unittest.TestCase):
    def record(self):
        sess = next(s for s in SESSIONS if s['SessionId'] == 44)
        members = sd.member_index(MEMBERS)
        people, rolls = {}, []
        bill = sd.cannabis_bills(BILLS)[0]
        votes = {69944: COMMITTEE_VOTE, 99999: FLOOR_VOTE}
        for a in sd.voted_actions(ACTIONS):
            vid = a['Vote']['VoteId']
            rolls.append(sd.roll_from_vote(votes[vid], a, bill, sess, members, people, f'{sd.BASE}Votes/{vid}'))
        return sd.record(rolls, people)

    def test_sessions(self):
        picked = sd.pick_sessions(SESSIONS, today=date(2026, 12, 13))
        self.assertEqual([s['SessionId'] for s in picked], [173, 44])
        self.assertEqual(sd.session_name(picked[0]), '2025 First Special Session')
        self.assertEqual(sd.session_name(picked[1]), '2021 Regular Session')

    def test_record(self):
        rec = self.record()
        self.assertEqual([b['bill_number'] for b in rec['bills']], ['HB 1225'])
        self.assertEqual(rec['bills'][0]['state_link'], 'https://sdlegislature.gov/Session/Bill/22245')
        self.assertEqual(len(rec['roll_calls']), 2)
        comm = next(r for r in rec['roll_calls'] if r['desc'].startswith('Committee'))
        self.assertIn('House State Affairs', comm['desc'])
        self.assertEqual(comm['chamber'], 'H')
        self.assertFalse(comm['is_passage'])
        self.assertEqual((comm['yea'], comm['nay'], comm['excused']), (1, 1, 1))
        self.assertEqual(comm['printed_tally']['yeas'], 11)
        self.assertEqual(comm['state_link'], 'https://sdlegislature.gov/api/Votes/69944')
        floor = next(r for r in rec['roll_calls'] if r['desc'].startswith('Floor'))
        self.assertTrue(floor['is_passage'])
        self.assertTrue(floor['passed'])
        self.assertEqual([v['vote_text'] for v in floor['votes']], ['Yea', 'Not voting'])
        anderson = rec['people']['SD-p320']
        self.assertEqual((anderson['name'], anderson['party'], anderson['district'], anderson['role']),
                         ('David L. Anderson', 'R', 'House District 16', 'Rep'))
        self.assertEqual(anderson['member_id'], 844)
        roe = rec['people']['SD-sm5555']  # not in the member list: no party or district invented
        self.assertEqual((roe['name'], roe['party'], roe['district']), ('Pat Roe', None, None))
        self.assertEqual(sd.UNMAPPED, set())

    def test_page(self):
        html = vote_pages.state_body('SD', 'South Dakota', self.record())
        self.assertIn('David L. Anderson', html)
        self.assertIn('adult-use retail marijuana', html)


if __name__ == '__main__':
    unittest.main()
