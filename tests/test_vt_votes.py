"""Tests for pipeline/vt_votes.py against real Vermont pages.

house_journal.txt: pdftotext -layout text of the House Journal of January 4, 2018 (hj180104.pdf), cut to the opening
items, the first and last roll calls on H.511 and the headings between them. senate_journal.txt: Senate Journal text
cut from February 28, 2019 (S.54 third reading), January 10, 2018 (a nomination roll call) and September 22, 2020
(S.54 conference report; H.688 veto override, printed with its bill number inline). journal_list.html: part of
/house/service/2026/journal. bills_passed_house_2018.json: the first rows of /bill/loadBillsPassed/2018/house from
H.511 on (H.511's date is from the same list)."""
import json
import unittest
from pathlib import Path

from pipeline import vt_votes as vt

FIX = Path(__file__).parent / 'fixtures' / 'vt'
BILLS = {'H.511': {'title': 'An act relating to eliminating penalties for possession of limited amounts of marijuana by '
                            'adults 21 years of age or older', 'act': '86'},
         'S.54': {'title': 'An act relating to the regulation of cannabis', 'act': '164'}}


class TestHouseJournal(unittest.TestCase):
    def setUp(self):
        vt.SKIPPED.clear()
        self.text = vt.clean((FIX / 'house_journal.txt').read_text(encoding='utf-8'))

    def test_headers_removed(self):
        self.assertNotIn('JOURNAL OF THE HOUSE', self.text)
        self.assertNotIn('THURSDAY, JANUARY 04, 2018', self.text)

    def test_rolls(self):
        rcs = vt.house_rolls(self.text)
        self.assertEqual(len(rcs), 2)
        a, b = rcs
        self.assertEqual((a['bill'], a['yeas'], a['nays'], a['result']), ('H.511', 62, 83, 'negative'))
        self.assertEqual(a['question'], 'Shall the House postpone action until January 18, 2018?')
        self.assertEqual(len(a['votes']['Yea']), 62)
        self.assertEqual(len(a['votes']['Nay']), 83)
        self.assertEqual(a['votes']['Absent'], ['Ainsworth of Royalton', 'Hebert of Vernon', 'Belaski of Windsor',
                                                'Rachelson of Burlington'])
        # a town carried to the next line joins its name; the vote-explained asterisk is dropped
        self.assertIn('Dickinson of St. Albans Town', a['votes']['Yea'])
        self.assertIn('Donahue of Northfield', a['votes']['Yea'])
        self.assertIn('Chesnut-Tangerman of Middletown Springs', a['votes']['Nay'])
        self.assertIn('Copeland-Hanzas of Bradford', a['votes']['Nay'])
        self.assertIn('Townsend of South Burlington', a['votes']['Nay'])
        self.assertTrue(all(' of ' in n for k in a['votes'] for n in a['votes'][k]))
        self.assertEqual((b['bill'], b['yeas'], b['nays']), ('H.511', 81, 63))
        self.assertEqual(len(b['votes']['Yea']), 81)
        self.assertEqual(len(b['votes']['Absent']), 5)

    def test_to_rolls(self):
        people = {}
        rolls = vt.to_rolls('H', vt.house_rolls(self.text), BILLS, 2018, 'u', '2018-01-04', people)
        self.assertEqual(len(rolls), 2)
        self.assertFalse(rolls[0]['passage'])
        self.assertTrue(rolls[1]['passage'])
        self.assertEqual(rolls[1]['session_name'], '2017-2018 Session')
        self.assertEqual(rolls[1]['bill_link'], 'https://legislature.vermont.gov/bill/status/2018/H.511')
        self.assertEqual(rolls[1]['status'], 'Act 86')
        self.assertEqual(rolls[1]['tally'], {'yea': 81, 'nay': 63})
        self.assertEqual(people['H2018-ancel-of-calais'], {'name': 'Ancel of Calais', 'last_name': 'Ancel', 'party': None,
                                                           'district': None, 'role': 'Rep'})
        self.assertEqual(sum(1 for _, v in rolls[0]['votes'] if v == 'Absent'), 4)

    def test_not_cannabis_bill_dropped(self):
        self.assertEqual(vt.to_rolls('H', vt.house_rolls(self.text), {'S.54': BILLS['S.54']}, 2018, 'u', 'd', {}), [])

    def test_mismatch_skipped(self):
        text = self.text.replace('Yeas, 81. Nays, 63.', 'Yeas, 82. Nays, 63.')
        rolls = vt.to_rolls('H', vt.house_rolls(text), BILLS, 2018, 'u', '2018-01-04', {})
        self.assertEqual(len(rolls), 1)
        self.assertEqual(len(vt.SKIPPED), 1)

    def test_taken_up(self):
        self.assertEqual(vt.bills_taken_up(self.text), {'H.511', 'H.563'})

    def test_message_is_not_a_heading(self):
        msg = ('\n   The Senate has considered House bill of the following title:\n   H. 99. An act relating to '
               'something else.\n   And has passed the same in concurrence.\n')
        text = self.text.replace('Those who voted in the affirmative are:', msg + 'Those who voted in the affirmative are:', 1)
        self.assertEqual(vt.house_rolls(text)[0]['bill'], 'H.511')
        self.assertNotIn('H.99', vt.bills_taken_up(text))


class TestSenateJournal(unittest.TestCase):
    def setUp(self):
        vt.SKIPPED.clear()
        self.text = vt.clean((FIX / 'senate_journal.txt').read_text(encoding='utf-8'))

    def test_rolls(self):
        rcs = vt.senate_rolls(self.text)
        self.assertEqual([(r['bill'], r['yeas'], r['nays']) for r in rcs],
                         [('S.54', 23, 5), (None, 29, 0), ('S.54', 23, 6), ('H.688', 22, 8)])
        a, nom, conf, veto = rcs
        self.assertEqual(a['question'], 'third reading of the bill was ordered')
        self.assertEqual(a['votes']['Nay'], ['Brock', 'Collamore', 'Mazza', 'McNeil', 'Nitka'])
        self.assertEqual(a['votes']['Absent'], ['Pearson', 'Starr'])
        self.assertEqual(len(a['votes']['Yea']), 23)
        self.assertEqual(nom['votes']['Nay'], [])
        self.assertEqual(conf['question'], 'Shall the Senate accept and adopt the report of the Committee of Conference?')
        self.assertIn('McCormack', conf['votes']['Nay'])  # printed "*McCormack" (explained vote)
        self.assertEqual(conf['votes']['Absent'], ['Cummings'])
        self.assertEqual(veto['question'], 'Shall the bill pass, notwithstanding the refusal of the Governor to approve it?')

    def test_to_rolls(self):
        rolls = vt.to_rolls('S', vt.senate_rolls(self.text), BILLS, 2020, 'u', '2020-09-22', {})
        self.assertEqual(len(rolls), 2)
        self.assertEqual([r['passage'] for r in rolls], [False, True])
        self.assertEqual(rolls[0]['motion'], 'Third reading of the bill was ordered')


class TestRun(unittest.TestCase):
    """run() end to end on the fixtures, with the network and pdftotext replaced."""

    def test_run(self):
        import pipeline.votes_common as vc
        house = (FIX / 'house_journal.txt').read_text(encoding='utf-8').encode()
        listing = ('<li><a href="/Documents/2018/Docs/JOURNAL/hj180103.pdf">Wednesday, January 3, 2018 </a></li>'
                   '<li><a href="/Documents/2018/Docs/JOURNAL/hj180104.pdf">Thursday, January 4, 2018 </a></li>'
                   '<li><a href="/Documents/2018/Docs/JOURNAL/hj180105.pdf">Friday, January 5, 2018 </a></li>')
        rows = json.loads((FIX / 'bills_passed_house_2018.json').read_text(encoding='utf-8'))
        both = {'data': [dict(rows['data'][0], SortMeetingDate='1/5/2018')]}
        got, written = [], {}

        def fake_get(self, url, **kw):
            got.append(url)
            if '/loadBillsPassed/2018/both' in url:
                return json.dumps(both).encode()
            if '/loadBillsPassed/2018/' in url:
                return json.dumps({'data': []}).encode()
            if '/loadBillsPassed/' in url:
                raise OSError('not in this test')
            if url.endswith('/house/service/2018/journal'):
                return listing.encode()
            if url.endswith('/journal'):
                return b''
            if url.endswith('hj180104.pdf'):
                return house
            return b'nothing on this day'

        saved = (vc.Fetcher.get, vt.pdf_text, vt.write)
        vc.Fetcher.get = fake_get
        vt.pdf_text = lambda raw: raw.decode()
        vt.write = lambda st, rec: written.setdefault('rec', rec) and 0
        try:
            vt.SKIPPED.clear()
            vt.NOT_READ.clear()
            from datetime import date
            vt.run(date(2018, 6, 1))
        finally:
            vc.Fetcher.get, vt.pdf_text, vt.write = saved
        rec = written['rec']
        self.assertEqual(len(rec['roll_calls']), 2)
        self.assertEqual({r['date'] for r in rec['roll_calls']}, {'2018-01-04'})
        # the walk back from January 5 stops at January 4, the day H.511 was taken up
        self.assertIn('https://legislature.vermont.gov/Documents/2018/Docs/JOURNAL/hj180105.pdf', got)
        self.assertNotIn('https://legislature.vermont.gov/Documents/2018/Docs/JOURNAL/hj180103.pdf', got)
        self.assertEqual(rec['bills'][0]['state_link'], 'https://legislature.vermont.gov/bill/status/2018/H.511')


class TestLists(unittest.TestCase):
    def test_passed_list(self):
        rows = vt.passed_list((FIX / 'bills_passed_house_2018.json').read_bytes())
        self.assertEqual(rows[0], {'bill': 'H.511', 'date': '2017-03-29', 'title': BILLS['H.511']['title'], 'act': '86'})
        self.assertEqual([r['bill'] for r in rows if vt.CANNABIS.search(r['title'])], ['H.511'])

    def test_journal_days(self):
        days = vt.journal_days((FIX / 'journal_list.html').read_text(encoding='utf-8'))
        self.assertEqual(days[0], ('2025-03-20', 'https://legislature.vermont.gov/Documents/2026/Docs/JOURNAL/hj250320.pdf'))
        self.assertEqual([d for d, _ in days], ['2025-03-20', '2025-03-21', '2025-03-25', '2025-03-26', '2025-03-27'])

    def test_plan(self):
        days = {'H': [(f'2025-03-{d:02d}', f'h{d}') for d in (20, 21, 25, 26, 27)],
                'S': [(f'2025-03-{d:02d}', f's{d}') for d in (21, 26, 27)]}
        lists = {'house': {'H.321': '2025-03-25'}, 'senate': {'H.321': '2025-03-27'}, 'both': {'H.321': '2025-03-27'}}
        fixed, walks = vt.plan(days, lists)
        self.assertEqual([u for _, _, u in fixed], ['h21', 'h25', 's26', 's27'])
        self.assertEqual(walks[0], ('H.321', 'H', [('2025-03-27', 'h27'), ('2025-03-26', 'h26'), ('2025-03-25', 'h25'),
                                                   ('2025-03-21', 'h21'), ('2025-03-20', 'h20')]))

    def test_bienniums(self):
        from datetime import date
        self.assertEqual(vt.bienniums(date(2026, 12, 21)), [2026, 2024, 2022, 2020, 2018])
        self.assertEqual(vt.bienniums(date(2027, 1, 5)), [2028, 2026, 2024, 2022, 2020, 2018])


if __name__ == '__main__':
    unittest.main()
