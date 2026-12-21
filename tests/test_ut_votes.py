import unittest
import urllib.error
from datetime import date
from pathlib import Path
from unittest import mock

from pipeline import ut_votes as ut
from pipeline import votes_common as vc

FIX = Path(__file__).parent / 'fixtures' / 'ut'


def read(name):
    return (FIX / name).read_text(encoding='utf-8')


class FakeFetcher:
    """Serves the saved le.utah.gov pages; anything else answers 404, as a missing page would."""
    PAGES = {
        ut.JOURNAL_INDEX: 'journal_index.html',
        ut.BILL_LIST.format(s='2024GS'): 'billlist_2024GS.html',
        ut.BILL_LIST.format(s='2019S1'): 'billlist_2019S1.html',
        'https://le.utah.gov/~2024/bills/static/SB0233.html': 'bill_2024GS_SB0233.html',
        'https://le.utah.gov/~2019s1/bills/static/SB1002.html': 'bill_2019S1_SB1002.html',
        ut.JOURNALS.format(s='2024GS'): 'journals_2024GS.html',
        ut.JOURNALS.format(s='2019S1'): 'journals_2019S1.html',
        'https://le.utah.gov/~2024/journal/s0032.txt': 'j2024_s0032.txt',
        'https://le.utah.gov/~2024/journal/s0037.txt': 'j2024_s0037.txt',
        'https://le.utah.gov/~2024/journal/h0045.txt': 'j2024_h0045.txt',
        'https://le.utah.gov/~2019S1/journal/h0001.txt': 'j2019s1_h0001.txt',
        'https://le.utah.gov/~2019S1/journal/s0001.txt': 'j2019s1_s0001.txt',
    }

    def __init__(self, *a, **kw):
        self.log, self.asked = [], []

    def get(self, url, **kw):
        self.asked.append(url)
        if url in self.PAGES:
            return read(self.PAGES[url]).encode('utf-8')
        if 'billlist.jsp' in url:
            return b'<html></html>'
        raise urllib.error.HTTPError(url, 404, 'Not Found', {}, None)

    def text(self, url, **kw):
        return self.get(url).decode('utf-8')


class TestUtah(unittest.TestCase):
    def setUp(self):
        ut.SKIPPED.clear()
        ut.NOT_READ.clear()

    def test_sessions(self):
        got = ut.sessions(read('journal_index.html'), date(2026, 12, 21))
        self.assertEqual(got[0], ('2026GS', '2026 General Session', 2026))
        self.assertEqual(got[-1], ('2017GS', '2017 General Session', 2017))
        keys = [k for k, _, _ in got]
        self.assertNotIn('2027GS', keys)
        self.assertIn('2023y1', keys)  # kept as the site writes it, for its URLs
        self.assertIn(('2021X1', '2021 First Senate Extraordinary Session', 2021), got)
        self.assertEqual(len(got), 31)

    def test_bill_lists(self):
        bills = ut.bill_list(read('billlist_2024GS.html'))
        self.assertEqual([(b['label'], b['version'], b['title']) for b in bills][-1],
                         ('S.B. 233', 'Third Substitute', 'Medical Cannabis Amendments'))
        self.assertEqual(bills[0]['url'], 'https://le.utah.gov/~2024/bills/static/HB0052.html')
        self.assertTrue(all(vc.CANNABIS.search(b['title']) for b in bills))
        empty = ut.bill_list(read('billlist_2019S1.html'))
        self.assertEqual([b['label'] for b in empty], ['H.B. 1001', 'H.B. 1002', 'H.B. 1003', 'H.J.R. 101', 'S.B. 1001', 'S.B. 1002'])
        self.assertTrue(all(b['title'] == '' for b in empty))  # this list prints no titles: the bill page is read
        self.assertEqual(ut.bill_label('SCR', '007'), 'S.C.R. 7')

    def test_bill_pages(self):
        page = read('bill_2024GS_SB0233.html')
        self.assertEqual(ut.page_title(page, 'S.B. 233'), 'Medical Cannabis Amendments')
        rows = ut.status_rows(page)
        # committee votes (Senate Comm, House Comm) and voice votes are not floor roll calls
        self.assertEqual([(r['date'], r['chamber'], r['tally']) for r in rows],
                         [('2024-02-16', 'S', (23, 0, 6)), ('2024-02-22', 'S', (21, 2, 6)),
                          ('2024-03-01', 'H', (69, 1, 5)), ('2024-03-01', 'S', (24, 1, 4))])
        self.assertEqual([ut.is_passage(r['action']) for r in rows], [False, True, True, True])
        hb = ut.status_rows(read('bill_2018S3_HB3001.html'))
        self.assertEqual([(r['action'], ut.is_passage(r['action']), ut.result_of(r['action'])) for r in hb][:2],
                         [('House/ substitute adoption failed from # 6 to # 1', False, False),
                          ('House/ floor amendment failed # 4', False, False)])
        self.assertTrue(ut.is_passage('Senate/ passed 2nd & 3rd readings/ suspension'))
        self.assertFalse(ut.is_passage('Senate/ refuses to concur with House amendments'))

    def test_journal_lists(self):
        days = ut.journal_days(read('journals_2024GS.html'))
        self.assertEqual(days[('H', '2024-03-01')], {'day': 45, 'pdf': 'https://le.utah.gov/~2024/journal/h0045.pdf',
                                                     'txt': 'https://le.utah.gov/~2024/journal/h0045.txt'})
        self.assertNotIn(('S', '2024-03-01'), days)  # the Senate's last day is not on the list
        old = ut.journal_days(read('journals_2018S3.html'))
        self.assertEqual(old[('S', '2018-12-03')]['txt'], None)  # PDF only

    def test_text_journal(self):
        rolls = ut.journal_rolls(read('j2019s1_s0001.txt'), 'txt')
        # three votes to consent to appointments come before the bills: they are not tied to S.B. 1002
        self.assertEqual([r['bill'] for r in rolls][:5], [None, None, None, ('SB', 1001), ('SB', 1002)])
        sb = rolls[4]
        self.assertEqual(sb['tally'], {'yea': 27, 'nay': 0, 'absent_or_not_voting': 2})
        self.assertEqual(sb['sections']['absent or not voting'], ['Bramble', 'Weiler'])
        self.assertEqual(ut.roll_ok(sb), (True, ''))
        house = ut.journal_rolls(read('j2019s1_h0001.txt'), 'txt')
        self.assertIn('Moss C', house[0]['sections']['voting in the affirmative'])
        self.assertTrue(all(ut.roll_ok(r)[0] for r in house))

    def test_wrapped_names_2024(self):
        rolls = ut.journal_rolls(read('j2024_s0032.txt'), 'txt')
        sb = [r for r in rolls if r['bill'] == ('SB', 233)][0]
        names = sb['sections']['voting in the affirmative']
        self.assertIn('Johnson J.', names)  # printed across a line break
        self.assertIn('Vickers E.', names)
        self.assertEqual(len(names), 23)

    def test_pdf_journal(self):
        rolls = ut.journal_rolls(read('j2018s3_h0001.pdf.txt'), 'pdf')
        hb = [r for r in rolls if r['bill'] == ('HB', 3001)]
        self.assertEqual([ut.status_key(r['tally']) for r in hb], [(12, 61, 2), (27, 45, 3), (60, 13, 2)])
        self.assertTrue(all(ut.roll_ok(r)[0] for r in hb))
        neg = hb[0]['sections']['voting in the negative']
        self.assertIn('Chavez-Houck', hb[0]['sections']['voting in the affirmative'])
        self.assertIn('Edwards', neg)  # names after a page header are kept
        rows = ut.status_rows(read('bill_2018S3_HB3001.html'))
        paired = ut.match([r for r in rows if r['chamber'] == 'H'], hb)
        self.assertEqual([why for _, _, why in paired], ['', '', ''])
        self.assertTrue(ut.journal_date_ok(read('j2018s3_h0001.pdf.txt'), '2018-12-03'))
        self.assertFalse(ut.journal_date_ok(read('j2018s3_h0001.pdf.txt'), '2018-12-04'))

    def test_count_check(self):
        roll = ut.journal_rolls(read('j2024_h0045.txt'), 'txt')[0]
        self.assertEqual(ut.roll_ok(roll), (True, ''))
        roll['sections']['voting in the negative'] = []
        roll['counts']['nay'] = 0
        self.assertFalse(ut.roll_ok(roll)[0])
        dup = {'tally': {'yea': 2, 'nay': 0}, 'counts': {'yea': 2}, 'sections': {'voting in the affirmative': ['Moss', 'Moss']}}
        self.assertFalse(ut.roll_ok(dup)[0])

    def test_ambiguous_not_paired(self):
        row = {'tally': (27, 0, 2), 'action': 'Senate/ passed 3rd reading'}
        a = {'tally': {'yea': 27, 'nay': 0, 'absent_or_not_voting': 2}, 'bill_near': True}
        self.assertEqual(ut.match([row], [a, dict(a)])[0][1], None)
        self.assertIs(ut.match([row], [a, dict(a, bill_near=False)])[0][1], a)

    def test_run(self):
        fake = FakeFetcher()
        out = {}
        with mock.patch.object(ut.vc, 'Fetcher', lambda *a, **k: fake), \
                mock.patch.object(ut.vc, 'carry_forward', lambda state, rec, **k: rec), \
                mock.patch.object(ut.vc, 'write', lambda state, rec: out.setdefault('rec', rec) and 0):
            ut.run(date(2026, 12, 21))
        rec = out['rec']
        got = sorted((r['bill_number'], r['session_name'], r['date'], r['chamber'], r['yea'], r['nay'], r['nv'], r['is_passage'])
                     for r in rec['roll_calls'])
        self.assertEqual(got, [
            ('S.B. 1002', '2019 First Special Session', '2019-09-16', 'H', 66, 0, 9, True),
            ('S.B. 1002', '2019 First Special Session', '2019-09-16', 'S', 27, 0, 2, True),
            ('S.B. 233', '2024 General Session', '2024-02-16', 'S', 23, 0, 6, False),
            ('S.B. 233', '2024 General Session', '2024-02-22', 'S', 21, 2, 6, True),
            ('S.B. 233', '2024 General Session', '2024-03-01', 'H', 69, 1, 5, True)])
        self.assertTrue(any('S.B. 233 2024-03-01 (S)' in s for s in ut.SKIPPED))  # no Senate journal for that day
        self.assertNotIn('svotes', ' '.join(fake.asked))
        sb = [b for b in rec['bills'] if b['bill_number'] == 'S.B. 1002'][0]
        self.assertEqual(sb['title'], 'Medical Cannabis Amendments')
        r = [x for x in rec['roll_calls'] if x['bill_number'] == 'S.B. 233' and x['chamber'] == 'H'][0]
        self.assertEqual(r['source_file'], 'https://le.utah.gov/~2024/journal/h0045.txt')
        self.assertEqual(r['printed_tally'], {'yea': 69, 'nay': 1, 'absent_or_not_voting': 5})
        self.assertIn('UT-H2024-thurston-n', {v['people_id'] for v in r['votes']})


if __name__ == '__main__':
    unittest.main()
