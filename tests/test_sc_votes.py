import unittest
from datetime import date
from pathlib import Path

from pipeline import sc_votes as sc

FIX = Path(__file__).parent / 'fixtures' / 'sc'
J = 'https://www.scstatehouse.gov/sess{s}/{j}.htm'


def read(name):
    return (FIX / name).read_text(encoding='utf-8')


def bill(name, number):
    return next(b for b in sc.bill_list(read(name)) if b['number'] == number)


class TestSouthCarolina(unittest.TestCase):
    def setUp(self):
        sc.SKIPPED.clear()

    def test_sessions(self):
        self.assertEqual(sc.sessions(date(2026, 12, 21)),
                         [(126, 2025, 2026), (125, 2023, 2024), (124, 2021, 2022), (123, 2019, 2020), (122, 2017, 2018)])
        self.assertEqual(sc.sessions(date(2027, 1, 13))[0], (127, 2027, 2028))

    def test_roll_call_code(self):
        self.assertEqual(sc.roll_call_code(read('actions_125.html')), '345')

    def test_bill_list(self):
        bills = sc.bill_list(read('bills_125.html'))
        self.assertEqual([(b['prefix'], b['number']) for b in bills], [('S', 422), ('S', 423), ('S', 424)])
        self.assertEqual([b['number'] for b in bills if sc.CANNABIS.search(b['title'])], [423])
        b = bills[1]
        self.assertEqual(b['type'], 'General Bill')
        self.assertTrue(b['title'].startswith('A BILL TO AMEND THE SOUTH CAROLINA CODE OF LAWS SO AS TO ENACT THE '
                                              '"SOUTH CAROLINA COMPASSIONATE CARE ACT"'))
        self.assertTrue(b['sponsors'].startswith('Davis, Hutto, Grooms'))
        enacted = bill('bills_123.html', 3449)  # "H*3449 (Rat #0023, Act #0014 of 2019) General Bill"
        self.assertEqual((enacted['prefix'], enacted['type'], enacted['act']), ('H', 'General Bill', 'Act No. 14 of 2019'))
        self.assertTrue(enacted['title'].startswith('AN ACT TO AMEND CHAPTER 55, TITLE 46'))

    def test_roll_rows(self):
        rows = sc.roll_rows(bill('bills_125.html', 423)['history'])
        self.assertEqual([(r['date'], r['tally']['yea'], r['tally']['nay']) for r in rows],
                         [('2024-02-01', 25, 16), ('2024-02-06', 26, 13), ('2024-02-13', 26, 17), ('2024-02-14', 24, 19)])
        self.assertEqual(rows[3]['motion'], 'Read third time and sent to House')
        self.assertEqual(rows[0]['motion'], 'Motion For Special Order Failed')
        self.assertEqual(rows[3]['journal'], J.format(s='125_2023-2024', j='sj24/20240214'))
        self.assertEqual(rows[3]['journal_page'], '31')

    def test_house_journal(self):
        rolls = sc.journal_rolls(read('hj_20190221.htm'))
        self.assertEqual([(r['bill'], r['tally']) for r in rolls],
                         [('H 3449', {'yea': 97, 'nay': 0}), ('H 3659', {'yea': 110, 'nay': 0})])
        yea = rolls[0]['sections']['yea']
        self.assertEqual((yea[0], len(yea[1])), (97, 97))
        self.assertIn('Alexander', yea[1])
        self.assertEqual(rolls[0]['sections']['nay'], (0, []))

    def test_senate_journal_names(self):
        rolls = sc.journal_rolls(read('sj_20240214.htm'))
        self.assertEqual([(r['bill'], r['tally']['yea'], r['tally']['nay']) for r in rolls], [('S 423', 39, 4), ('S 423', 24, 19)])
        yea, nay = rolls[1]['sections']['yea'], rolls[1]['sections']['nay']
        self.assertIn('Johnson, Michael', yea[1])
        self.assertIn('Johnson, Kevin', nay[1])
        self.assertEqual((len(yea[1]), len(nay[1])), (24, 19))

    def test_senate_2017_layout(self):
        # 2017 journals print "Total--36<br>NAYS<p>Total--0" inside one bold block.
        rolls = sc.journal_rolls(read('sj_20170502.htm'))
        self.assertEqual([r['bill'] for r in rolls], ['S 648', 'H 3531', 'H 3559'])
        self.assertEqual(rolls[0]['sections']['nay'], (0, []))
        self.assertEqual(rolls[2]['sections']['nay'], (1, ['Rice']))
        self.assertIn('Matthews, Margie', rolls[0]['sections']['yea'][1])

    def test_rolls_2024(self):
        people = {}
        b = bill('bills_125.html', 423)
        out = sc.rolls_for(b, 125, 2023, {J.format(s='125_2023-2024', j='sj24/20240214'): sc.journal_rolls(read('sj_20240214.htm'))},
                           people)
        self.assertEqual(len(out), 1)  # only the February 14 journal is in the fixture
        r = out[0]
        self.assertEqual((r['bill'], r['date'], r['chamber'], r['session_name']), ('S 423', '2024-02-14', 'S', '2023-2024 Regular Session'))
        self.assertTrue(r['passage'])
        self.assertEqual(r['motion'], 'Read third time and sent to House (Senate Journal page 31)')
        self.assertEqual(sum(v == 'Yea' for _, v in r['votes']), 24)
        self.assertEqual(sum(v == 'Nay' for _, v in r['votes']), 19)
        self.assertIn('S125-johnson-michael', people)
        self.assertEqual(people['S125-johnson-kevin']['last_name'], 'Johnson')
        self.assertEqual(r['bill_link'], 'https://www.scstatehouse.gov/billsearch.php?billnumbers=423&session=125&summary=B')
        self.assertEqual(len([x for x in sc.SKIPPED if 'journal not read' in x]), 3)

    def test_rolls_2025_2026(self):
        b = bill('bills_126.html', 3924)
        journals = {J.format(s='126_2025-2026', j='hj25/20250409'): sc.journal_rolls(read('hj_20250409.htm')),
                    J.format(s='126_2025-2026', j='sj26/20260324'): sc.journal_rolls(read('sj_20260324.htm'))}
        out = sc.rolls_for(b, 126, 2025, journals, {})
        got = {(r['date'], r['chamber']): r for r in out}
        self.assertEqual(sorted(got), [('2025-04-09', 'H'), ('2026-03-24', 'S')])
        house = got[('2025-04-09', 'H')]
        self.assertEqual((len(house['votes']), house['tally']), (104, {'yea': 102, 'nay': 2}))
        self.assertFalse(house['passage'])  # second reading
        senate = got[('2026-03-24', 'S')]  # three amendment roll calls on the bill that day are not in its history
        self.assertEqual((len(senate['votes']), senate['passage']), (43, True))
        self.assertTrue(senate['motion'].startswith('Read third time and sent to House'))

    def test_rolls_2017(self):
        b = bill('bills_122.html', 3559)
        out = sc.rolls_for(b, 122, 2017, {J.format(s='122_2017-2018', j='sj17/20170502'): sc.journal_rolls(read('sj_20170502.htm'))}, {})
        self.assertEqual([(r['date'], r['tally']) for r in out], [('2017-05-02', {'yea': 35, 'nay': 1})])

    def test_mismatch_skipped(self):
        b = bill('bills_125.html', 423)
        rolls = sc.journal_rolls(read('sj_20240214.htm'))
        rolls[1]['sections']['nay'][1].pop()  # one name short of "Total--19"
        out = sc.rolls_for(b, 125, 2023, {J.format(s='125_2023-2024', j='sj24/20240214'): rolls}, {})
        self.assertEqual(out, [])
        self.assertTrue(any('nay printed 19 (Total--19, history 19), names 18' in x for x in sc.SKIPPED))

    def test_ambiguous_skipped(self):
        b = bill('bills_125.html', 423)
        rolls = sc.journal_rolls(read('sj_20240214.htm'))
        rolls[0]['tally'] = {'yea': 24, 'nay': 19}  # two journal roll calls with the history's totals: not guessed
        out = sc.rolls_for(b, 125, 2023, {J.format(s='125_2023-2024', j='sj24/20240214'): rolls}, {})
        self.assertEqual(out, [])
        self.assertTrue(any('1 history roll call(s) with Yeas 24 Nays 19 but 2 in the journal' in x for x in sc.SKIPPED))

    def test_record(self):
        b = bill('bills_125.html', 423)
        people = {}
        out = sc.rolls_for(b, 125, 2023, {J.format(s='125_2023-2024', j='sj24/20240214'): sc.journal_rolls(read('sj_20240214.htm'))},
                           people)
        rec = sc.record(out, people)
        self.assertEqual(rec['state'], 'SC')
        self.assertEqual(len(rec['roll_calls']), 1)
        self.assertEqual(rec['roll_calls'][0]['yea'], 24)
        self.assertEqual(len(rec['people']), 43)


if __name__ == '__main__':
    unittest.main()
