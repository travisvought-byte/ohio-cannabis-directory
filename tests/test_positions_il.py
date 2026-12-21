"""Illinois committee witness slips (pipeline/positions_il.py), read from trimmed real pages and exports saved from
www.ilga.gov through GitHub Actions on December 21, 2026 (tests/fixtures/positions/il/)."""
import unittest
from pathlib import Path

from pipeline import positions_il as il

FIX = Path(__file__).resolve().parent / 'fixtures' / 'positions' / 'il'


def fix(name):
    return (FIX / name).read_text(encoding='utf-8')


HB1438 = {'bill_number': 'HB 1438', 'title': 'CANNABIS REGULATION & TAX ACT', 'topic': 'adult use',
          'session_name': '101st General Assembly (2019-2020)',
          'state_link': 'https://www.ilga.gov/Legislation/BillStatus?DocNum=1438&GAID=15&DocTypeID=HB&LegId=115810&SessionID=108'}
HB3470 = {'bill_number': 'HB 3470', 'title': 'CANNABIS-UNION REP', 'topic': 'other',
          'session_name': '104th General Assembly (2025-2026)',
          'state_link': 'https://www.ilga.gov/Legislation/BillStatus?DocNum=3470&GAID=18&DocTypeID=HB&LegId=162113&SessionID=114'}
SB2023 = {'bill_number': 'SB 2023', 'title': 'BANKING-CANNABIS BUSINESSES', 'topic': 'banking',
          'session_name': '101st General Assembly (2019-2020)',
          'state_link': 'https://www.ilga.gov/Legislation/BillStatus?DocNum=2023&GAID=15&DocTypeID=SB&LegId=119957&SessionID=108'}


class FakeFetcher:
    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def text(self, url, headers=None, **kw):
        self.asked.append((url, headers))
        if url not in self.pages:
            raise OSError('HTTP Error 500: test')
        return self.pages[url]


def page_url(bill):
    return il.PAGE.format(**il.bill_ids(bill['state_link']))


class Parse(unittest.TestCase):
    def test_page_lists_documents_counts_and_export(self):
        info = il.read_page(fix('page-hb1438.html'), 'HB', '1438')
        self.assertEqual(info['documents'], [('146929', 'HB1438'), ('152030', 'House Amendment 001'),
                                             ('154390', 'Senate Amendment 001'), ('154547', 'Senate Amendment 002')])
        self.assertEqual(info['export'], ('146929', 'HB1438'))
        self.assertEqual(info['counts'], {'Proponent': 2, 'Opponent': 2, 'No Position': 1})
        one = il.read_page(fix('page-hb3470.html'), 'HB', '3470')
        self.assertEqual(one['documents'], [('201901', 'HB3470')])

    def test_page_without_the_bill_is_not_read(self):
        self.assertIsNone(il.read_page(fix('page-no-ga-cookie.html'), 'HB', '1438'))
        self.assertIsNone(il.read_page(fix('page-hb1438.html'), 'SB', '1438'))

    def test_export_rows(self):
        rows, bad = il.parse_export(fix('export-sb2023-151082.txt'))
        self.assertEqual((len(rows), bad), (57, []))
        self.assertEqual(rows[0]['Representation'], '')
        empty, _ = il.parse_export(fix('export-hb1438-154390.txt'))
        self.assertEqual(empty, [])
        with self.assertRaises(ValueError):
            il.parse_export('<html>error</html>')

    def test_counts_checked_against_the_page(self):
        rows, _ = il.parse_export(fix('export-hb1438-146929.txt'))
        self.assertEqual(il.count_check(rows, {'Proponent': 2, 'Opponent': 2, 'No Position': 1}), '')
        self.assertIn('Opponent: 2 in export, 3 on page', il.count_check(rows, {'Proponent': 2, 'Opponent': 3, 'No Position': 1}))

    def test_people_for_themselves_are_left_out(self):
        for rep, name in [('Self', 'A B'), ('', 'A B'), ('Patient', 'A'), ('citizen of IL', 'A'), ('Myself', 'A'),
                          ('Ami Schneider- self', 'Ami Schneider'), ('On behalf of self', 'A'), ('NA', 'A')]:
            self.assertTrue(il.is_self(rep, name), rep)
        for rep in ('Illinois Family', 'Illinois Credit Union League', 'FirstCash, Inc.', 'Pro-Family Alliance',
                    'Illinois Department of Financial and Professional Regulations'):
            self.assertFalse(il.is_self(rep, 'A B'), rep)


class Build(unittest.TestCase):
    def setUp(self):
        rows, _ = il.parse_export(fix('export-sb2023-151082.txt'))
        self.got, self.left = il.build(rows, SB2023, 'SB2023', '151082', 'u', 'p')

    def test_positions_as_filed(self):
        by = {(p['organization'], p['hearing']): p for p in self.got}
        bankers = [p for p in self.got if p['organization'] == 'Illinois Bankers Association']
        self.assertEqual(sorted(p['hearing'] for p in bankers), ['2019-03-20 11:00', '2019-04-30 15:30', '2019-05-07 15:30'])
        self.assertTrue(all(p['position'] == 'Support' and p['position_as_filed'] == 'Proponent' for p in bankers))
        dfpr = by[('Illinois Department of Financial and Professional Regulations', '2019-05-07 15:30')]
        self.assertEqual((dfpr['position'], dfpr['position_as_filed']), ('On (neither for nor against)', 'No Position On Merits'))
        kreider = by[('Kreider Services', '2019-03-20 11:00')]
        self.assertEqual(kreider['witnesses'], [{'name': 'Mike Grady', 'firm': 'Strategic Advocacy Group'}])
        self.assertEqual((kreider['committee'], kreider['position_dates'], kreider['bill'], kreider['document']),
                         ('Financial Institutions', '2019-03-20', 'SB 2023', 'SB2023'))
        pfa = by[('Pro-Family Alliance', '2019-04-30 15:30')]
        self.assertEqual((pfa['position'], [w['name'] for w in pfa['witnesses']]), ('Oppose', ['Molly Malone', 'Ralph Rivera']))

    def test_no_individuals(self):
        names = {w['name'] for p in self.got for w in p['witnesses']}
        self.assertNotIn('Matthew Slade', names)
        self.assertNotIn('Aaron Stephenson', names)
        self.assertFalse(any(il.is_self(p['organization'], '') for p in self.got))
        self.assertGreater(self.left, 20)


class Run(unittest.TestCase):
    def test_full_bill(self):
        ex = il.EXPORT.format(doc='201901', name='HB3470')
        f = FakeFetcher({page_url(HB3470): fix('page-hb3470.html'), ex: fix('export-hb3470-201901.txt')})
        got, attempts = il.positions(fetcher=f, bills=[HB3470], old=[])
        orgs = {p['organization'] for p in got}
        self.assertIn('IL AFL-CIO', orgs)
        self.assertIn('International Brotherhood of Teamsters Joint Council 25', orgs)
        self.assertNotIn('Myself', orgs)
        nurses = [p for p in got if p['organization'].startswith('National Nurses')]
        self.assertEqual(len(nurses), 2)  # two hearings
        self.assertTrue(all(a.get('read_on') for a in attempts))
        self.assertIn('ILGA.Web.GANum=104', f.asked[0][1]['Cookie'])
        self.assertEqual(got[0]['source'], {'name': il.SOURCE_NAME, 'url': ex})

    def test_missing_document_keeps_previous_entries(self):
        pages = {page_url(HB1438): fix('page-hb1438.html')}
        for doc, name in (('146929', 'export-hb1438-146929.txt'), ('152030', 'export-hb1438-152030.txt'),
                          ('154390', 'export-hb1438-154390.txt')):
            pages[il.EXPORT.format(doc=doc, name='HB1438')] = fix(name)
        old = [{'organization': 'Earlier Org', 'bill': 'HB 1438', 'session': HB1438['session_name']},
               {'organization': 'Other', 'bill': 'HB 9', 'session': HB1438['session_name']}]
        got, attempts = il.positions(fetcher=FakeFetcher(pages), bills=[HB1438], old=old)
        self.assertEqual([p['organization'] for p in got], ['Earlier Org'])
        failed = [a for a in attempts if a.get('tried_on')]
        self.assertEqual(len(failed), 1)
        self.assertIn('legdocid=154547', failed[0]['url'])
        first = next(a for a in attempts if 'legdocid=146929' in a.get('url', ''))
        self.assertNotIn('note', first['result'])

    def test_empty_page_is_a_failed_read(self):
        f = FakeFetcher({page_url(HB1438): fix('page-no-ga-cookie.html')})
        got, attempts = il.positions(fetcher=f, bills=[HB1438], old=[])
        self.assertIsNone(got)
        self.assertIn('did not show this bill', attempts[0]['result'])

    def test_time_budget(self):
        ticks = iter([0, 10_000, 10_000, 10_000])
        got, attempts = il.positions(fetcher=FakeFetcher({}), bills=[HB1438], old=[], clock=lambda: next(ticks))
        self.assertIsNone(got)
        self.assertIn('time budget', attempts[0]['result'])

    def test_bill_order_newest_first(self):
        self.assertEqual(il.ga_of('101st General Assembly (2019-2020)'), (101, 2019, 2020))


if __name__ == '__main__':
    unittest.main()
