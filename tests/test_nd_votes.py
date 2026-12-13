"""North Dakota votes from the Assembly's own data files (pipeline/nd_votes.py), on rows trimmed from the real
68th Assembly files (roll_call.json, bills.json, members.json)."""
import sys
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.nd_votes as nd  # noqa: E402
import vote_pages  # noqa: E402

SRC = 'https://ndlegis.gov/api/assembly/68-2023/data/roll_call.json'
ROLLS = [
    {'id': '202301S00007', 'session_id': '202301', 'bill': 'SB 2055', 'chamber': 'Senate', 'date': '2023-01-06T12:38:00',
     'description': 'Final Passage', 'division': None, 'passed': True, 'total_yeas': 43, 'total_nays': 0, 'total_absent': 4,
     'member_votes': [{'member_id': 3221, 'name': 'Axtman, Michelle', 'vote': 'Absent'},
                      {'member_id': 3225, 'name': 'Barta, Jeff', 'vote': 'Yea'}]},
    {'id': '202301H00208', 'session_id': '202301', 'bill': 'HB 1202', 'chamber': 'House', 'date': '2023-01-31T13:51:00',
     'description': 'Final Passage', 'division': None, 'passed': False, 'total_yeas': 55, 'total_nays': 37, 'total_absent': 2,
     'member_votes': [{'member_id': 3208, 'name': 'Anderson, Karen A.', 'vote': 'Yea'},
                      {'member_id': 1462, 'name': 'Anderson, Bert', 'vote': 'Nay'},
                      {'member_id': 1482, 'name': 'Anderson, Dick', 'vote': 'Nay'},
                      {'member_id': 9999, 'name': 'Doe, Jane', 'vote': 'Absent'}]},
    {'id': '202301H00218', 'session_id': '202301', 'bill': 'HB 1202', 'chamber': 'House', 'date': '2023-02-01T13:33:00',
     'description': 'Reconsideration', 'division': None, 'passed': True, 'total_yeas': 58, 'total_nays': 34, 'total_absent': 2,
     'member_votes': [{'member_id': 1462, 'name': 'Anderson, Bert', 'vote': 'Nay'},
                      {'member_id': 3208, 'name': 'Anderson, Karen A.', 'vote': 'Yea'}]},
    {'id': '202301H09999', 'session_id': '202301', 'bill': None, 'chamber': 'House', 'date': '2023-02-01T13:40:00',
     'description': 'Motions and Resolutions', 'division': None, 'passed': True, 'member_votes': []},
]
BILLS = {
    '1202': {'name': 'HB 1202', 'number': '1202', 'session_id': '202301', 'session_name': '2023 Regular Session',
             'title': 'A BILL for an Act to create and enact section 19-24.1-24.1 and a new subsection to section 19-24.1-36 of '
                      'the North Dakota Century Code, relating to regulating edible medical marijuana products; ...',
             'url': 'https://ndlegis.gov/assembly/68-2023/regular/bill-overview/bo1202.html', 'current_status': 'Failed in House'},
    '2055': {'name': 'SB 2055', 'number': '2055', 'session_id': '202301', 'session_name': '2023 Regular Session',
             'title': 'AN ACT to create and enact section 26.1-26-13.5 of the North Dakota Century Code, relating to the '
                      'withdrawal of producer licensing applications; ...',
             'url': 'https://ndlegis.gov/assembly/68-2023/regular/bill-overview/bo2055.html', 'current_status': 'Governor signed'},
}
MEMBERS = [
    {'id': 1462, 'name': 'Anderson, Bert', 'salutation': 'Representative', 'chamber': 'House', 'party': 'Republican',
     'district': '2', 'url': 'https://ndlegis.gov/biography/bert-anderson', 'active': True},
    {'id': 1482, 'name': 'Anderson, Dick', 'salutation': 'Representative', 'chamber': 'House', 'party': 'Republican',
     'district': '6', 'url': 'https://ndlegis.gov/biography/dick-anderson', 'active': True},
    {'id': 3208, 'name': 'Anderson, Karen A.', 'salutation': 'Representative', 'chamber': 'House', 'party': 'Democratic',
     'district': '19', 'url': 'https://ndlegis.gov/biography/karen-a-anderson', 'active': True},
]


class NorthDakotaVotes(unittest.TestCase):
    def record(self):
        people = nd.member_people(MEMBERS)
        picked = nd.cannabis_bills(BILLS)
        return nd.record(nd.rolls_for(ROLLS, picked, people, SRC), people)

    def test_assemblies(self):
        self.assertEqual(nd.assemblies(date(2027, 3, 1)), ['70-2027', '69-2025', '68-2023', '67-2021', '66-2019', '65-2017'])
        self.assertEqual(nd.assemblies(date(2026, 3, 1))[0], '69-2025')

    def test_record(self):
        rec = self.record()
        self.assertEqual([b['bill_number'] for b in rec['bills']], ['HB 1202'])
        bill = rec['bills'][0]
        self.assertEqual(bill['state_link'], 'https://ndlegis.gov/assembly/68-2023/regular/bill-overview/bo1202.html')
        self.assertEqual(bill['status'], 'Failed in House')
        self.assertEqual(len(rec['roll_calls']), 2)
        final = next(r for r in rec['roll_calls'] if 'Final Passage' in r['desc'])
        self.assertTrue(final['is_passage'])
        self.assertFalse(final['passed'])
        self.assertEqual((final['yea'], final['nay'], final['absent']), (1, 2, 1))
        self.assertEqual(final['printed_tally'], {'yeas': 55, 'nays': 37, 'absent': 2})
        self.assertEqual(final['state_link'], SRC)
        recon = next(r for r in rec['roll_calls'] if 'Reconsideration' in r['desc'])
        self.assertFalse(recon['is_passage'])
        karen = rec['people']['ND-m3208']
        self.assertEqual((karen['name'], karen['party'], karen['district'], karen['role']),
                         ('Karen A. Anderson', 'D', 'House District 19', 'Rep'))
        self.assertEqual(karen['url'], 'https://ndlegis.gov/biography/karen-a-anderson')
        doe = rec['people']['ND-m9999']  # in the roll call but not the member file: no party or district invented
        self.assertEqual((doe['name'], doe['party'], doe['district']), ('Jane Doe', None, None))
        self.assertEqual(rec['sessions'][0]['year_start'], 2023)
        self.assertEqual(nd.UNMAPPED, set())
        self.assertEqual(nd.vote_text('Yea'), 'Yea')

    def test_page(self):
        html = vote_pages.state_body('ND', 'North Dakota', self.record())
        self.assertIn('Karen A. Anderson', html)
        self.assertIn('ndlegis.gov', html)


if __name__ == '__main__':
    unittest.main()
