import unittest
from pathlib import Path

from pipeline import ga_votes as ga

FIX = Path(__file__).parent / 'fixtures' / 'ga'
S2023 = (1031, '2023-2024 Regular Session', 2023, 2024)


def raw(name):
    return (FIX / name).read_bytes()


class TestGeorgia(unittest.TestCase):
    def setUp(self):
        ga.SKIPPED.clear()
        self.roster = ga.members(raw('members_1031.xml'))

    def test_sessions(self):
        s = ga.sessions(raw('sessions.xml'))
        self.assertEqual(s[0], (1034, '2026 Special Session', 2026, 2026))
        self.assertEqual(s[-1], (25, '2017-2018 Regular Session', 2017, 2018))
        self.assertIn(S2023, s)
        self.assertNotIn(24, [x[0] for x in s])  # 2015-2016 is before FROM_YEAR
        self.assertEqual(len(s), 10)

    def test_index_and_match(self):
        idx = ga.bill_index(raw('index_1031.xml'))
        picked = [num for _, num, cap in idx if ga.CANNABIS.search(cap)]
        self.assertEqual(picked, ['HB 196', 'HB 1322', 'HR 1168', 'SB 22', 'SB 494'])
        self.assertEqual(idx[3], (67195, 'HB 1322', 'Georgia Hemp Farming Act; regulate consumable hemp products'))

    def test_members(self):
        m = self.roster[754]
        self.assertEqual((m['name'], m['last_name'], m['party'], m['district'], m['role']),
                         ('John Albers', 'Albers', 'R', '56', 'Sen'))
        self.assertEqual(self.roster[5025]['party'], 'D')
        self.assertEqual(self.roster[5025]['role'], 'Rep')

    def test_detail(self):
        d = ga.detail(raw('detail_67195.xml'))
        self.assertEqual((d['id'], d['bill'], d['status'], d['status_date']),
                         (67195, 'HB 1322', 'Senate Read and Referred', '2024-03-04'))
        self.assertEqual(d['latest_version'], 'https://www.legis.ga.gov/api/legislation/document/20232024/224565')
        self.assertEqual(d['votes'], [{'vote_id': 23119, 'branch': 'House', 'caption': 'PASSAGE', 'date': '2024-02-29',
                                       'number': '641', 'tally': {'Yeas': 166, 'Nays': 3, 'NotVoting': 4, 'Excused': 7}}])

    def test_house_roll(self):
        d = ga.detail(raw('detail_67195.xml'))
        v = ga.vote(raw('vote_23119.xml'))
        self.assertEqual(v['tally'], d['votes'][0]['tally'])
        self.assertEqual(len(v['members']), 180)
        people = {}
        r = ga.roll(S2023, d, v, self.roster, people)
        self.assertIsNotNone(r, ga.SKIPPED)
        self.assertEqual((r['bill'], r['chamber'], r['date'], r['session_name']), ('HB 1322', 'H', '2024-02-29', S2023[1]))
        self.assertTrue(r['passage'])
        self.assertEqual(r['motion'], 'PASSAGE (House Vote #641, 9:22 PM)')
        self.assertEqual(r['bill_link'], 'https://www.legis.ga.gov/api/legislation/document/20232024/224565')
        self.assertIn('GetVote, VoteId 23119', r['source'])
        texts = [t for _, t in r['votes']]
        self.assertEqual((texts.count('Yea'), texts.count('Nay'), texts.count('Excused'), texts.count('Not voting')),
                         (166, 3, 7, 4))
        self.assertEqual(people['H2023-5025']['name'], 'Solomon Adesanya')  # from the member list
        self.assertEqual(people['H2023-5025']['party'], 'D')
        other = people['H2023-5044']  # not in the trimmed member list: printed name and district, no party
        self.assertEqual((other['name'], other['district'], other['party']), ('ADEYINA, 110TH', '110', None))

    def test_senate_roll(self):
        d = {'id': 63654, 'bill': 'SB 22', 'caption': 'Hemp Farming; ...', 'status': 'Senate Recommitted',
             'status_date': '2023-02-22'}
        v = ga.vote(raw('vote_21025.xml'))
        self.assertEqual(v['tally'], {'Yeas': 29, 'Nays': 26, 'NotVoting': 0, 'Excused': 1})
        people = {}
        r = ga.roll(S2023, d, v, self.roster, people)
        self.assertEqual(len(r['votes']), 56)
        self.assertEqual(r['chamber'], 'S')
        self.assertTrue(r['passage'])  # PASSAGE BY SUBSTITUTE
        self.assertEqual(people['S2023-754']['party'], 'R')
        self.assertEqual(r['status'], 'Senate Recommitted (2023-02-22)')

    def test_count_mismatch_skipped(self):
        d = ga.detail(raw('detail_67195.xml'))
        v = ga.vote(raw('vote_23119.xml'))
        v['tally']['Yeas'] = 165
        self.assertIsNone(ga.roll(S2023, d, v, self.roster, {}))
        self.assertIn('Yeas printed 165, names 166', ga.SKIPPED[0])

    def test_unknown_or_wrong_item_skipped(self):
        d = ga.detail(raw('detail_67195.xml'))
        v = ga.vote(raw('vote_23119.xml'))
        v['members'][0] = (v['members'][0][0], v['members'][0][1], 'Unknown')
        self.assertIsNone(ga.roll(S2023, d, v, self.roster, {}))
        v = ga.vote(raw('vote_21025.xml'))
        self.assertIsNone(ga.roll(S2023, d, v, self.roster, {}))  # vote 21025 is on SB 22, not HB 1322
        self.assertEqual(len(ga.SKIPPED), 2)

    def test_passage(self):
        yes = ['PASSAGE', 'PASSAGE BY SUBSTITUTE', 'PASSAGE AS AMENDED', 'Agree to Senate Sub as Am',
               'AGREE TO HOUSE SUBSTITUTE AS AMENDED', 'ADOPT', 'ADOPTION OF CONSTITUTIONAL AMENDMENT BY SUBSTITUTE']
        no = ['DISAGREE TO HOUSE AMENDMENT TO SENATE SUBSTITUTE', 'ADOPTION OF AMENDMENT #4 BY THE SENATOR FROM THE 52ND',
              'ADOPTION OF THE AMENDMENT BY THE SEN FROM THE 56TH AS AMENDED', 'MOTION FOR RECONSIDERATION',
              'MOTION TO TABLE', 'Recede', 'Reconsider', 'MOTION FOR THE PREVIOUS QUESTION', 'Attendance']
        self.assertTrue(all(ga.is_passage(c) for c in yes))
        self.assertFalse(any(ga.is_passage(c) for c in no))

    def test_envelope(self):
        body = ga.envelope('GetVote', VoteId=21025).decode()
        self.assertIn('<GetVote xmlns="http://www.legis.ga.gov/2009/01/01/services/"><VoteId>21025</VoteId></GetVote>', body)

    def test_search_page(self):
        rows, total = ga.search_page(raw('search_thc_27_p2.xml'))
        self.assertEqual(total, 8)  # second page (StartIndex 5) of the THC search in 2019-2020
        self.assertEqual(len(rows), 3)
        self.assertEqual(rows[-1], (58019, 'SB 481', 'Crimes and Offenses; low THC oil, marijuana, and tetrahydrocannabinols '
                                                     'do not include certain federally approved products; provide'))
        body = ga.envelope('GetLegislationSearchResultsPaged', Keywords='THC', SessionId=27, PageSize=100,
                           StartIndex=0).decode()
        self.assertIn('<d:Keywords>THC</d:Keywords><d:Session><d:Id>27</d:Id></d:Session></Constraints>', body)

    def test_official_title_match(self):
        d = ga.detail(raw('detail_55000.xml'))
        self.assertEqual(d['bill'], 'HB 324')
        self.assertIsNone(ga.CANNABIS.search(d['caption']))  # "Georgia's Hope Act; enact"
        self.assertTrue(ga.CANNABIS.search(d['summary']))     # "... dispensing of low THC oil ..."
        self.assertEqual(len(d['votes']), 6)

    def test_record(self):
        d = ga.detail(raw('detail_67195.xml'))
        people = {}
        r = ga.roll(S2023, d, ga.vote(raw('vote_23119.xml')), self.roster, people)
        rec = ga.record([r], people)
        self.assertEqual(rec['state'], 'GA')
        self.assertEqual(len(rec['roll_calls']), 1)
        rc = rec['roll_calls'][0]
        self.assertEqual((rc['yea'], rc['nay'], rc['excused']), (166, 3, 7))
        self.assertEqual(rec['bills'][0]['title'], 'Georgia Hemp Farming Act; regulate consumable hemp products')


    def test_run_offline(self):
        files = {('GetSessions', None): 'sessions.xml', ('GetLegislationForSession', 1031): 'index_1031.xml',
                 ('GetMembersBySession', 1031): 'members_1031.xml', ('GetLegislationDetail', 67195): 'detail_67195.xml',
                 ('GetLegislationDetail', 55000): 'detail_55000.xml', ('GetVote', 23119): 'vote_23119.xml'}

        def fake_call(f, op, **p):
            key = p.get('SessionId') if op in ('GetLegislationForSession', 'GetMembersBySession') else \
                p.get('LegislationId', p.get('VoteId'))
            if op == 'GetLegislationSearchResultsPaged':
                if p['SessionId'] == 1031 and p['Keywords'] == 'THC':
                    return raw('search_thc_27_p2.xml')  # a real page; its leads have no detail fixture here
                raise OSError('not in the fixtures')
            if (op, key) not in files:
                raise OSError('not in the fixtures')
            return raw(files[(op, key)])

        out = {}
        saved = ga.call, ga.write, ga.carry_forward
        ga.call = fake_call
        ga.write = lambda st, rec: out.setdefault('rec', rec) and 0
        ga.carry_forward = lambda st, rec, *a: out.setdefault('failed', a) and rec
        try:
            ga.NOT_READ.clear()
            ga.run()
        finally:
            ga.call, ga.write, ga.carry_forward = saved
        rec = out['rec']
        self.assertEqual([r['bill_number'] for r in rec['roll_calls']], ['HB 1322'])
        self.assertEqual(len(ga.NOT_READ), 9)  # the other sessions' bill lists are not in the fixtures
        self.assertIn('GA|2023-2024 Regular Session|HB 196', out['failed'][0])


if __name__ == '__main__':
    unittest.main()
