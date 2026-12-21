import unittest
from datetime import date
from pathlib import Path

from pipeline import wy_votes as w

FIX = Path(__file__).parent / 'fixtures' / 'wy'


def digest(name):
    return (FIX / name).read_text()


def pending(*names):
    out = []
    for n in names:
        text = digest(n)
        year, bill = int(n.split('_')[1]), n.split('_')[2].split('.')[0]
        out += [(year, bill, 'title', rc, None, w.act_title(text), None) for rc in w.roll_calls(text)]
    return out


class TestWyoming(unittest.TestCase):
    def setUp(self):
        w.SKIPPED.clear()
        w.NOT_READ.clear()

    def test_sessions_and_labels(self):
        self.assertEqual(w.years(date(2026, 12, 21))[:2], [2026, 2025])
        self.assertEqual(w.years(date(2026, 12, 21))[-1], 2017)
        self.assertEqual(w.session_name(2025), '2025 General Session')
        self.assertEqual(w.session_name(2024), '2024 Budget Session')
        self.assertEqual(w.session_name(2021, 1), '2021 Special Session')
        self.assertEqual(w.label('HB0171'), 'HB 171')
        self.assertEqual(w.label('SF1001'), 'SF 1001')

    def test_bill_list(self):
        got = w.cannabis_bills((FIX / 'list_2019_trimmed.json').read_text())
        self.assertEqual([(b, t) for b, t, _ in got], [('HB0100', 'Use of hemp extracts.')])

    def test_digest_roll_calls(self):
        text = digest('digest_2019_HB0171.txt')
        self.assertTrue(w.act_title(text).startswith('AN ACT relating to food and drugs; amending substances'))
        rcs = w.roll_calls(text)
        self.assertEqual(len(rcs), 7)  # 4 committee + 3 floor
        self.assertEqual(rcs[2]['when'], (2, 5, 2019, 'H 3rd Reading:Passed 60-0-0-0-0'))
        people = {}
        r = w.roll_for(2019, 'HB0171', 'Hemp', rcs[5], people)
        self.assertEqual((r['date'], r['chamber'], r['passage'], r['passed']), ('2019-02-25', 'S', True, True))
        self.assertEqual(r['tally'], {'yea': 26, 'nay': 3, 'excused': 1, 'absent': 0, 'conflicts': 0})
        self.assertIn(('S2019-agar', 'Excused'), r['votes'])
        self.assertIn(('S2019-von-flatern', 'Yea'), r['votes'])
        self.assertEqual(r['source'], 'https://wyoleg.gov/2019/Digest/HB0171.pdf')
        self.assertEqual(r['session_name'], '2019 General Session')
        self.assertIsNone(w.roll_for(2019, 'HB0171', 'Hemp', rcs[0], {}))  # committee vote
        self.assertEqual(w.SKIPPED, [])

    def test_failed_and_introduction(self):
        r = w.roll_for(2021, 'SF0090', 't', w.roll_calls(digest('digest_2021_SF0090.txt'))[1], {})
        self.assertEqual((r['passage'], r['passed'], len(r['votes'])), (True, False, 30))
        r = w.roll_for(2024, 'SF0032', 't', w.roll_calls(digest('digest_2024_SF0032.txt'))[0], {})
        self.assertEqual((r['motion'], r['passage']), ('Introduced and Referred to S01 - Judiciary 28-3-0-0-0', False))
        self.assertNotIn('President Driskill', [n for n, _ in r['votes']])
        self.assertIn(('S2023-driskill', 'Yea'), r['votes'])

    def test_qualified_names(self):
        names = w.split_names({'Ayes': 'Banks, Bear, Byron, Campbell, K, Chestek',
                               'Nays': 'Brown, G, Campbell, E, Guggenmos, Rodriguez- Williams',
                               'Excused': 'Brown, L, Riggins'})
        self.assertEqual(names['Ayes'], ['Banks', 'Bear', 'Byron', 'Campbell, K', 'Chestek'])
        self.assertEqual(names['Nays'], ['Brown, G', 'Campbell, E', 'Guggenmos', 'Rodriguez-Williams'])
        self.assertEqual(names['Excused'], ['Brown, L', 'Riggins'])
        r = w.roll_for(2023, 'HB0108', 't', w.roll_calls(digest('digest_2023_HB0108.txt'))[1], {})
        got = [k for k, _ in r['votes']]
        for k in ('H2023-larsen-lloyd', 'H2023-larson-jt', 'H2023-burkhart-jr', 'H2023-zwonitzer-dan',
                  'H2023-zwonitzer-dave', 'H2023-sommers', 'H2023-rodriguez-williams'):
            self.assertIn(k, got)

    def test_learned_names_across_roll_calls(self):
        # SF 32's House vote prints "Larsen, Lloyd, Locke", which only reads right once "Larsen, Lloyd" is known
        # from another roll call of the same legislature (HB 108 in 2023).
        alone = w.collect(pending('digest_2024_SF0032.txt'), {})
        self.assertEqual(len(alone), 2)
        self.assertEqual(len(w.SKIPPED), 1)
        w.SKIPPED.clear()
        rolls = w.collect(pending('digest_2023_HB0108.txt', 'digest_2024_SF0032.txt'), {})
        self.assertEqual(len(rolls), 6)
        self.assertEqual(w.SKIPPED, [])

    def test_mismatch_skipped(self):
        rc = w.roll_calls(digest('digest_2021_SF0090.txt'))[1]
        rc = dict(rc, totals=dict(rc['totals'], Ayes=10))
        self.assertIsNone(w.roll_for(2021, 'SF0090', 't', rc, {}))
        self.assertEqual(len(w.SKIPPED), 1)

    def test_record(self):
        people = {}
        rolls = w.collect(pending('digest_2019_HB0171.txt', 'digest_2021_SF0090.txt', 'digest_2023_HB0108.txt',
                                  'digest_2024_SF0032.txt'), people)
        rec = w.record(rolls, people)
        self.assertEqual(rec['state'], 'WY')
        self.assertEqual(len(rec['roll_calls']), 10)
        self.assertEqual(len(rec['bills']), 4)
        self.assertTrue(all(b['act_title'].startswith('AN ACT') for b in rec['bills']))
        self.assertEqual({s['session_name'] for s in rec['sessions']},
                         {'2019 General Session', '2021 General Session', '2023 General Session',
                          '2024 Budget Session'})


if __name__ == '__main__':
    unittest.main()
