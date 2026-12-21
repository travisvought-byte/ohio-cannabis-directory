import unittest
from datetime import date
from pathlib import Path

from pipeline import positions_wi as p

FIX = Path(__file__).parent / 'fixtures' / 'positions' / 'wi'
REC = 'https://docs.legis.wisconsin.gov/{}'
SB188 = {'bill_number': 'SB 188', 'title': 'Relating to: regulating hemp, providing an exemption from emergency rule '
         'procedures, granting rule-making authority, and providing a penalty.', 'topic': 'hemp',
         'session_name': '2019 Regular Session'}


def read(name):
    return (FIX / name).read_text(encoding='utf-8')


class FakeFetcher:
    """Serves fixtures by URL; any other docs.legis page is a 404, and lobbying.wi.gov is refused as by robots.txt."""

    def __init__(self, pages):
        self.pages, self.log = pages, []

    def get(self, url, **kw):
        if 'lobbying.wi.gov' in url:
            self.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': 'skipped: robots.txt disallows'})
            raise PermissionError(url)
        if url not in self.pages:
            self.log.append({'url': url, 'tried_on': date.today().isoformat(), 'result': 'failed: HTTP Error 404'})
            raise RuntimeError(url)
        body = self.pages[url].encode('utf-8')
        self.log.append({'url': url, 'read_on': date.today().isoformat(), 'bytes': len(body)})
        return body

    def text(self, url, **kw):
        return self.get(url).decode('utf-8')


class TestWisconsinPositions(unittest.TestCase):
    def test_record_links(self):
        self.assertEqual(p.record_links(read('bill-2017-sb10.html')), [
            REC.format('2017/related/records/assembly/children_and_families/1372951'),
            REC.format('2017/related/records/senate/judiciary_and_public_safety/1370038')])

    def test_sb10_2017(self):
        url = REC.format('2017/related/records/senate/judiciary_and_public_safety/1370038')
        rows = p.parse_record(read('rocp-2017-sb10-senate-1370038.html'), url,
                              {'bill_number': 'SB 10', 'title': 'Relating to: definition of tetrahydrocannabinols and '
                               'the use of cannabidiol.', 'session_name': '2017 Regular Session'})
        self.assertEqual([r['organization'] for r in rows], ['NORML', 'Decriminalize Oshkosh', 'Madison NORML',
                                                            'WI Farmers Union', 'St. Croix Chippewa Indians of Wisconsin'])
        r = rows[0]
        self.assertEqual((r['position'], r['position_as_filed'], r['appearance']), ('Support', 'Appearances For', 'Testified'))
        self.assertEqual(r['witnesses'], [{'name': 'Andria Roberts'}])
        self.assertEqual((r['hearing_date'], r['position_dates'], r['record_date']), ('2017-01-31', 'January 31, 2017', '2017-02-02'))
        self.assertEqual(r['committee'], 'Senate Committee on Judiciary and Public Safety')
        self.assertEqual(r['source'], {'name': p.SOURCE, 'url': url})
        self.assertEqual(r['record_pdf'], url + '.pdf')
        self.assertEqual(rows[3]['appearance'], 'Registered, not testifying')
        self.assertTrue(all(r['bill'] == 'SB 10' and r['session'] == '2017 Regular Session' for r in rows))
        # people for themselves, legislators and a legislator's staff are not organizations
        names = {w['name'] for r in rows for w in r['witnesses']}
        self.assertFalse(names & {'Sally Schaeffer', 'Senator Van Wanggaard', 'Stephen Pienkos', 'Senator Tim Carpenter'})

    def test_sb188_2019_every_list(self):
        url = REC.format('2019/related/records/senate/agriculture_revenue_and_financial_institutions/1511415')
        rows = p.parse_record(read('rocp-2019-sb188-senate-1511415.html'), url, SB188)
        self.assertEqual(len(rows), 18)
        by = {(r['organization'], r['position_as_filed']): r for r in rows}
        alliance = by[('Wisconsin Hemp Alliance', 'Appearances For')]
        self.assertEqual(alliance['witnesses'], [{'name': 'Larry Konopacki'}, {'name': 'Rob Richard'}])
        self.assertEqual(alliance['topic'], 'hemp')
        self.assertEqual(by[('Wisconsin Chiefs of Police Association', 'Appearances Against')]['position'], 'Oppose')
        self.assertEqual(by[('Badger State Sheriffs Association', 'Appearances for Information Only')]['position'],
                         'On (neither for nor against)')
        self.assertEqual(by[('Wisconsin Professional Police Association', 'Registrations Against')]['position'], 'Oppose')
        self.assertEqual(by[('Wisconsin Attorney General', 'Registrations for Information Only')]['witnesses'],
                         [{'name': 'Josh Kaul'}])
        self.assertIn(('Department of Agriculture, Trade and Consumer Protection', 'Registrations For'), by)
        self.assertNotIn('Chief Dan Ault', {w['name'] for r in rows for w in r['witnesses']})

    def test_sb119_2017_names_with_dash(self):
        rows = p.parse_record(read('rocp-2017-sb119-senate-1406765.html'), 'u', SB188)
        orgs = [r['organization'] for r in rows]
        self.assertIn('UW Extension - Buffalo County', orgs)
        self.assertIn('EARTH Law, LLC', orgs)
        self.assertEqual(len(rows), 8)

    def test_ab440_2021_district_entries_left_out(self):
        rows = p.parse_record(read('rocp-2021-ab440-assembly-1640927.html'), 'u', {'bill_number': 'AB 440', 'title': 't'})
        self.assertEqual([(r['organization'], r['position']) for r in rows],
                         [('Eau Claire County Sheriff', 'Support'), ('WI Chiefs of Police', 'Support')])
        self.assertEqual(rows[0]['committee'], 'Assembly Committee on Substance Abuse and Prevention')

    def test_sb534_2025_titles_kept_as_printed(self):
        rows = p.parse_record(read('rocp-2025-sb534-senate-1970787.html'), 'u', {'bill_number': 'SB 534', 'title': 't'})
        by = {(r['organization'], r['position_as_filed']): r for r in rows}
        self.assertEqual(by[('St Croix Chippewa Indians of Wisconsin', 'Appearances For')]['witnesses'],
                         [{'name': 'Sr Intergovernmental Affairs Specialist Michael Decorah'}])
        self.assertIn(('Ho-Chunk Nation', 'Appearances For'), by)
        self.assertEqual(by[('Green Swan Hemp Company', 'Appearances Against')]['position'], 'Oppose')
        self.assertEqual(by[('Kind Oasis', 'Appearances for Information Only')]['position'], 'On (neither for nor against)')
        self.assertFalse(any('District' in r['organization'] for r in rows))
        self.assertEqual(rows[0]['hearing_date'], '2025-10-22')

    def test_record_without_hearing(self):
        self.assertEqual(p.parse_record(read('rocp-2017-ab75-assembly-1433091.html'), 'u', SB188), [])

    def test_positions_end_to_end(self):
        lists = {p.wv.BILLS.format(y=y, house=h): '' for y in (2025, 2023, 2021, 2019, 2017) for h in ('asm', 'sen')}
        lists[p.wv.BILLS.format(y=2025, house='asm')] = read('bills-asm-2025.html')
        sb10 = REC.format('2017/proposals/reg/sen/bill/sb10')
        pages = dict(lists)
        pages[sb10] = read('bill-2017-sb10.html')
        pages[REC.format('2017/related/records/senate/judiciary_and_public_safety/1370038')] = read('rocp-2017-sb10-senate-1370038.html')
        f = FakeFetcher(pages)
        out, attempts = p.positions(today=date(2026, 12, 21), fetcher=f)
        self.assertEqual(len(out), 5)  # SB 10 (2017) is in WI.json; its Senate record is served, the Assembly one is not
        self.assertEqual(out[0]['bill'], 'SB 10')
        self.assertEqual(attempts[0]['result'], 'skipped: robots.txt disallows')
        self.assertIn('lobbying.wi.gov', attempts[0]['url'])
        self.assertIn({'url': REC.format('2017/related/records/senate/judiciary_and_public_safety/1370038'),
                       'read_on': date.today().isoformat(), 'bytes': len(pages[REC.format(
                           '2017/related/records/senate/judiciary_and_public_safety/1370038')].encode()),
                       'result': '5 organization positions'}, attempts)
        # the 2025 Assembly list's cannabis bills were looked up (their histories are 404 here)
        self.assertTrue(any(a.get('url', '').endswith('/2025/proposals/reg/asm/bill/ab503') for a in attempts))

    def test_nothing_readable(self):
        out, attempts = p.positions(today=date(2026, 12, 21), fetcher=FakeFetcher({}))
        self.assertIsNone(out)
        self.assertTrue(attempts)


if __name__ == '__main__':
    unittest.main()
