import importlib
import json
import unittest
from datetime import date
from pathlib import Path

inv = importlib.import_module('pipeline.in_votes')  # `in` is a Python keyword, so the module is loaded by name

FIX = Path(__file__).parent / 'fixtures' / 'in'


def load(name):
    return json.loads((FIX / name).read_text(encoding='utf-8'))


def text(name):
    return (FIX / name).read_text(encoding='utf-8')


SESS_2018 = ('session_2018', '2018', '120', 2018, '2018 Regular Session')
SESS_2026 = ('session_2026', '2026', '124', 2026, '2026 Regular Session')
SESS_2021 = ('session_2021', '2021', '122', 2021, '2021 Regular Session')


class TestLists(unittest.TestCase):
    def test_sessions(self):
        s = inv.sessions(load('sessions.json'), today=date(2026, 12, 21))
        self.assertEqual(s[0][:2], ('session_2027', '2027'))
        self.assertEqual(s[-1], ('session_2017', '2017', '120', 2017, '2017 Regular Session'))
        self.assertIn(('session_2022ss1', '2022ss1', '122', 2022, '2022 1st Special Session'), s)
        self.assertEqual(len(s), 13)

    def test_cannabis_bills(self):
        picked = inv.cannabis_bills(load('bills_2018.json'))
        self.assertEqual(len(picked), 17)
        names = {b['base_name'] for b in picked}
        self.assertIn('SB0052', names)
        self.assertIn('HR0002', names)
        self.assertEqual(len(load('bills_2018.json')['bills']), 21)


class TestRollCallPdf(unittest.TestCase):
    def test_senate(self):
        rc = inv.parse_rollcall(text('SB0052.126_S.txt'))
        self.assertEqual((rc['number'], rc['date'], rc['result']), (126, '2018-02-05', 'Bill Passed'))
        self.assertEqual(rc['tally'], {'yea': 35, 'nay': 13, 'excused': 1, 'not_voting': 0})
        self.assertEqual(len(rc['members']['Yea']), 35)
        self.assertEqual(rc['members']['Excused'], ['Randolph'])
        self.assertEqual(rc['members']['Not voting'], [])
        self.assertIn('SB 52 - Young M - 3rd Reading', rc['lines'])

    def test_house_two_line_result(self):
        rc = inv.parse_rollcall(text('SB0052.408_H.txt'))
        self.assertEqual(rc['result'], 'Conference Committee Report Adopted')
        self.assertEqual(rc['date'], '2018-03-14')
        self.assertIn('Candelaria Reardon', rc['members']['Yea'])
        self.assertIn('Smith, M', rc['members']['Yea'])
        self.assertEqual(rc['members']['Not voting'], ['Mr. Speaker'])
        self.assertIsNone(inv.check(rc, {'yea': 97, 'nay': None, 'vote_rc_number': '408'}))

    def test_mismatch_is_refused(self):
        rc = inv.parse_rollcall(text('SB0052.126_S.txt').replace('Nay                             13',
                                                                  'Nay                             14'))
        self.assertIn('names under Nay', inv.check(rc, {'yea': 35, 'nay': 14}))
        rc = inv.parse_rollcall(text('SB0052.126_S.txt'))
        self.assertIn('bill record', inv.check(rc, {'yea': 36, 'nay': 13}))


class TestMembers(unittest.TestCase):
    def test_match(self):
        m = inv.Members(load('legislators_2026.json'), '124')
        self.assertEqual(m.find('Ford J.D.', 'S')['firstname'], 'J.D.')
        self.assertEqual(m.find('Walker G', 'S')['firstname'], 'Greg')
        self.assertEqual(m.find('Jackson, L', 'S')['firstname'], 'La Keisha')
        self.assertIsNone(m.find('Mr. Speaker', 'H'))
        key, p = m.person('Walker K', 'S')
        self.assertEqual((key, p['name'], p['party'], p['district']), ('legislator_kyle_walker_1', 'Kyle Walker', 'R', '31'))
        key, p = m.person('Mr. Speaker', 'H')
        self.assertEqual((key, p['name'], p['party'], p['last_name']), ('H124-mr-speaker', 'Mr. Speaker', None, None))

    def test_ambiguous_left_blank(self):
        m = inv.Members(load('legislators_2018.json'), '120')
        self.assertIsNone(m.find('Young', 'S'))  # two senators named Young in the 2018 list
        key, p = m.person('Young', 'S')
        self.assertEqual((key, p['party']), ('S120-young', None))


class TestRolls(unittest.TestCase):
    def setUp(self):
        inv.SKIPPED.clear()
        self.details = load('details_2018_SB0052.json')
        self.listed = next(b for b in load('bills_2018.json')['bills'] if b['base_name'] == 'SB0052')
        self.members = inv.Members(load('legislators_2018.json'), '120')

    def row(self, n):
        return next(r for r in self.details['roll_calls'] if r['vote_rc_number'] == n)

    def test_urls(self):
        self.assertEqual(inv.rollcall_url(SESS_2018, self.details['bill'], self.row('408')),
                         'https://iga.in.gov/pdf-documents/120/2018/senate/bills/SB0052/rollcalls/SB0052.408_H.pdf')
        self.assertEqual(inv.rollcall_url(SESS_2018, self.details['bill'], self.row('126')),
                         'https://iga.in.gov/pdf-documents/120/2018/senate/bills/SB0052/rollcalls/SB0052.126_S.pdf')

    def test_senate_third_reading(self):
        people = {}
        r = inv.roll_for(SESS_2018, self.listed, self.details, self.row('126'), text('SB0052.126_S.txt'),
                         self.members, people, 'u126')
        self.assertEqual((r['bill'], r['date'], r['chamber'], r['seq']), ('SB 52', '2018-02-05', 'S', 126))
        self.assertEqual(r['motion'], 'Third reading: passed; Roll Call 126: yeas 35, nays 13')
        self.assertTrue(r['passage'])
        self.assertTrue(r['passed'])
        self.assertEqual(r['title'], 'Low THC hemp extract.')
        self.assertEqual(r['bill_link'], 'https://iga.in.gov/legislative/2018/bills/senate/52')
        self.assertEqual(len(r['votes']), 49)
        self.assertEqual(sum(1 for _, v in r['votes'] if v == 'Nay'), 13)
        self.assertIn(('S120-young', 'Yea'), r['votes'])  # two Youngs in the member list: kept as printed
        randolph = dict(r['votes'])
        self.assertEqual([k for k, v in randolph.items() if v == 'Excused'], ['legislator_lonnie_randolph_160'])
        self.assertEqual(people['legislator_lonnie_randolph_160']['party'], 'D')

    def test_conference_report_is_passage(self):
        r = inv.roll_for(SESS_2018, self.listed, self.details, self.row('408'), text('SB0052.408_H.txt'),
                         self.members, {}, 'u408')
        self.assertTrue(r['passage'])
        self.assertTrue(r['passed'])
        self.assertEqual(r['chamber'], 'H')
        self.assertIn(('H120-mr-speaker', 'Not voting'), r['votes'])
        self.assertEqual(r['tally'], {'yea': 97, 'nay': 0, 'excused': 2, 'not_voting': 1})

    def test_wrong_pdf_is_skipped(self):
        r = inv.roll_for(SESS_2018, self.listed, self.details, self.row('412'), text('SB0052.126_S.txt'),
                         self.members, {}, 'u')
        self.assertIsNone(r)
        self.assertEqual(len(inv.SKIPPED), 1)

    def test_record(self):
        people = {}
        rolls = [inv.roll_for(SESS_2018, self.listed, self.details, self.row(n), text(f'SB0052.{n}_{c}.txt'),
                              self.members, people, f'u{n}') for n, c in (('126', 'S'), ('408', 'H'))]
        rec = inv.record(rolls, people)
        self.assertEqual(rec['state'], 'IN')
        self.assertEqual(len(rec['roll_calls']), 2)
        self.assertEqual(rec['bills'][0]['state_link'], 'https://iga.in.gov/legislative/2018/bills/senate/52')
        self.assertEqual(rec['sessions'][0]['cannabis_bills'], 1)


class TestOtherSessions(unittest.TestCase):
    def setUp(self):
        inv.SKIPPED.clear()

    def test_house_bill_2021(self):
        rc = inv.parse_rollcall(text('HB1224.180_H.txt'))
        self.assertIsNone(inv.check(rc, {'yea': 69, 'nay': 28, 'vote_rc_number': '180'}))
        self.assertEqual(rc['members']['Excused'], ['Speedy', 'Mr. Speaker'])
        self.assertEqual(inv.rollcall_url(SESS_2021, {'base_name': 'HB1224', 'origin_chamber': 'house'},
                                          {'vote_rc_number': '180', 'chamber': 'house'}),
                         'https://iga.in.gov/pdf-documents/122/2021/house/bills/HB1224/rollcalls/HB1224.180_H.pdf')

    def test_senate_2026_party(self):
        m = inv.Members(load('legislators_2026.json'), '124')
        listed = {'base_name': 'SB0250', 'label': 'SB 250', 'description': 'Regulation of hemp.',
                  'url': '/legislative/2026/bills/senate/250'}
        details = {'bill': {'short_description': 'Regulation of hemp.'}, 'bill_actions': []}
        row = {'vote_rc_number': '123', 'yea': 35, 'nay': 13, 'excused': 1, 'chamber': 'senate',
               'event_lpid': 's_bill_3rd_final_SB0250.17695564363866007'}
        people = {}
        r = inv.roll_for(SESS_2026, listed, details, row, text('SB0250.123_S.txt'), m, people, 'u')
        self.assertEqual(r['date'], '2026-01-28')
        self.assertEqual(r['motion'], 'Bill Passed')
        self.assertTrue(r['passage'])
        self.assertTrue(all(p['party'] in ('R', 'D') for p in people.values()), people)
        self.assertEqual(people['legislator_jd_ford_1']['name'], 'J.D. Ford')


class TestPassage(unittest.TestCase):
    def test_rules(self):
        self.assertTrue(inv.is_passage({'event_lpid': 'h_ccr_SB0052.1'}, 'Rules Suspended. Conference Committee Report 1: '
                                                                         'adopted by the House; Roll Call 408'))
        self.assertTrue(inv.is_passage({'event_lpid': 's_concur_HB1001.1'}, 'Motion to concur in House amendments'))
        self.assertFalse(inv.is_passage({'event_lpid': 'h_amend_HB1001.1'}, 'Amendment #2 failed; Roll Call 50'))
        self.assertFalse(inv.result_of('Bill Failed'))


if __name__ == '__main__':
    unittest.main()
