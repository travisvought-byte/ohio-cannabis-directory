"""Illinois votes (pipeline/il_votes.py). Fixtures are trimmed copies of real www.ilga.gov pages read on December 21,
2026: the General Assembly selector (/ga, options only), /Legislation (the Senate Bill ranges as served; the House Bill
block is the same markup with the House Bill link), rows of the 104th GA Senate Bill list 1-100, the Votes tabs of
SB 42 and HB 22, and the pdftotext -layout text of four roll call PDFs (SB 42 Senate third reading; HB 22 House third
reading, Senate third reading and House concurrence). No network."""
import ssl
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import il_votes as il  # noqa: E402
from pipeline import votes_common as vc  # noqa: E402

FIX = Path(__file__).parent / 'fixtures' / 'il'
GA104 = (18, 104, 2025, 2026)
SB42 = {'kind': 'SB', 'number': 42, 'gaid': 18, 'legid': 157147, 'sid': 114, 'title': 'VEH CD-CANNABIS IN VEHICLE'}
HB22 = {'kind': 'HB', 'number': 22, 'gaid': 18, 'legid': 155678, 'sid': 114, 'title': 'CROHNS AND COLITIS AWARENESS'}


def text(name):
    return (FIX / name).read_text(encoding='utf-8')


class TestIllinois(unittest.TestCase):
    def setUp(self):
        il.SKIPPED.clear()
        il.NOT_READ.clear()

    def test_assemblies(self):
        got = il.assemblies(text('ga.html'), GA104)
        self.assertEqual([g[1] for g in got], [104, 103, 102, 101, 100])
        self.assertEqual(got[3], (15, 101, 2019, 2020))
        self.assertEqual(il.session_name(101, 2019, 2020), '101st General Assembly (2019-2020)')
        self.assertEqual(il.session_name(102, 2021, 2022), '102nd General Assembly (2021-2022)')

    def test_ranges_and_bills(self):
        page = text('legislation.html')
        self.assertEqual(il.heading_ga(page), (104, 2025, 2026))
        self.assertEqual(il.current_ga_id(page), 18)
        rs = il.ranges(page)
        self.assertEqual({k for k, _ in rs}, {'HB', 'SB'})  # amendments (AM) are not listed
        url = ('https://www.ilga.gov/Legislation/RegularSession/SB?num1=0001&num2=0100&DocTypeID=SB'
               '&GaId=18&SessionId=114')
        self.assertIn(('SB', url), rs)
        lst = text('list_sb_0001.html')
        self.assertEqual(il.heading_ga(lst), (104, 2025, 2026))
        bs = il.bills(lst)
        self.assertEqual(bs[('SB', 42)], SB42)
        self.assertEqual([k for k, b in bs.items() if vc.CANNABIS.search(b['title'])], [('SB', 42)])

    def test_floor_votes_only(self):
        got = il.floor_votes(text('votehistory_hb22.html'))
        self.assertEqual([(c, l) for _, c, l in got], [('H', 'SCA0001 - Concurrence - May 31, 2025'),
                                                       ('S', 'HB0022 - Third Reading - May 29, 2025'),
                                                       ('H', 'HB0022 - Third Reading - Apr 09, 2025')])
        self.assertTrue(all('committeevotes' not in p for p, _, _ in got))
        self.assertEqual(il.floor_votes(text('votehistory_sb42.html')),
                         [('104/senate/10400SB0042_04102025_040000T.pdf', 'S', 'SB0042 - Third Reading - Apr 10, 2025')])
        self.assertEqual(il.floor_votes('<div>No Votes History Found</div>'), [])

    def test_senate_roll(self):
        people = {}
        r = il.roll_for(GA104, SB42, 'S', '104/senate/10400SB0042_04102025_040000T.pdf',
                        'SB0042 - Third Reading - Apr 10, 2025', text('senate_sb42_third.txt'), people)
        self.assertEqual((r['date'], r['bill'], r['chamber'], r['passage'], r['passed']), ('2025-04-10', 'SB 42', 'S', True, None))
        self.assertEqual(r['tally'], {'yea': 33, 'nay': 20, 'present': 0})
        self.assertEqual(len(r['votes']), 59)
        self.assertIn(('S104-glowiak-hilton', 'Not voting'), r['votes'])
        self.assertIn(('S104-loughran-cappel', 'Nay'), r['votes'])
        self.assertIn(('S104-arellano-l', 'Nay'), r['votes'])
        self.assertEqual(people['S104-arellano-l']['last_name'], 'Arellano')
        self.assertEqual(r['source'], 'https://www.ilga.gov/Documents/legislation/votehistory/104/senate/10400SB0042_04102025_040000T.pdf')
        self.assertEqual(r['session_name'], '104th General Assembly (2025-2026)')

    def test_house_rolls(self):
        people = {}
        r = il.roll_for(GA104, HB22, 'H', '104/house/10400HB0022_04092025_023000T.pdf',
                        'HB0022 - Third Reading - Apr 09, 2025', text('house_hb22_third.txt'), people)
        self.assertEqual((r['date'], r['passed'], r['motion']), ('2025-04-09', True, 'HB0022 - Third Reading: PASSED'))
        self.assertEqual(len(r['votes']), 118)
        self.assertIn(('H104-ammons', 'Excused'), r['votes'])
        self.assertIn(('H104-costa-howard', 'Yea'), r['votes'])
        c = il.roll_for(GA104, HB22, 'H', '104/house/10400HB0022sam001_05312025_010000C.pdf',
                        'SCA0001 - Concurrence - May 31, 2025', text('house_hb22_concur.txt'), people)
        self.assertEqual((c['tally'], c['passage'], c['passed']), ({'yea': 77, 'nay': 40, 'present': 0}, True, True))
        s = il.roll_for(GA104, HB22, 'S', '104/senate/10400HB0022_05292025_001000T.pdf',
                        'HB0022 - Third Reading - May 29, 2025', text('senate_hb22_third.txt'), people)
        self.assertIn(('S104-collins', 'Present'), s['votes'])
        rec = il.record([r, c, s], people)
        self.assertEqual(len(rec['roll_calls']), 3)
        self.assertEqual(rec['roll_calls'][0]['yea'], 77)
        self.assertEqual(il.SKIPPED, [])

    def test_mismatch_skipped(self):
        bad = text('senate_sb42_third.txt').replace('33 YEAS', '34 YEAS')
        self.assertIsNone(il.roll_for(GA104, SB42, 'S', '104/senate/x.pdf', 'SB0042 - Third Reading - Apr 10, 2025', bad, {}))
        self.assertEqual(len(il.SKIPPED), 1)
        self.assertIsNone(il.roll_for(GA104, SB42, 'S', '104/senate/x.pdf', 'SB0042', 'not a roll call', {}))

    def test_motion_words(self):
        self.assertEqual(il.motion_of('SCA0001 - Concurrence - May 31, 2025'), 'SCA0001 - Concurrence')
        self.assertTrue(il.is_passage('HB0022 - Third Reading'))
        self.assertFalse(il.is_passage('HFA0001 - Second Reading'))

    def test_run_offline(self):
        pages = {il.LEGISLATION: text('legislation.html'), il.GA_PAGE: '<select></select>',
                 'https://www.ilga.gov/Legislation/RegularSession/SB?num1=0001&num2=0100&DocTypeID=SB&GaId=18&SessionId=114':
                     text('list_sb_0001.html'),
                 il.VOTES.format(gaid=18, n=42, t='SB', leg=157147, sid=114): text('votehistory_sb42.html'),
                 il.PDF.format(path='104/senate/10400SB0042_04102025_040000T.pdf'): text('senate_sb42_third.txt')}

        class Fake:
            def __init__(self, *a, **k):
                self.log = []

            def get(self, url, **k):
                if url not in pages:
                    raise OSError('HTTP Error 404')
                return pages[url].encode()

            def text(self, url, **k):
                return self.get(url).decode()

        import tempfile
        from unittest import mock
        with tempfile.TemporaryDirectory() as d, mock.patch.object(il.vc, 'Fetcher', Fake), \
                mock.patch.object(il, 'install_tls'), mock.patch.object(il, 'pdf_text', lambda raw: raw.decode()), \
                mock.patch.object(il.vc, 'OUT', Path(d)):
            self.assertEqual(il.run(), 0)
            import json
            rec = json.loads((Path(d) / 'IL.json').read_text())
        self.assertEqual([r['bill_number'] for r in rec['roll_calls']], ['SB 42'])
        self.assertEqual(rec['bills'][0]['title'], 'VEH CD-CANNABIS IN VEHICLE')

    def test_certificate_loads(self):
        ctx = ssl.create_default_context()
        ctx.load_verify_locations(cafile=str(il.CERT))
        self.assertTrue(any('OV R40' in str(c.get('subject')) for c in ctx.get_ca_certs()))
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)


class TestCookie(unittest.TestCase):
    def test_ga_cookie_matches_site_selector(self):
        self.assertEqual(il.ga_cookie(17, 103, 2023, 2024),
                         'ILGA.Web.GAId=17; ILGA.Web.GANum=103; ILGA.Web.GALabel=103rd%20General%20Assembly%20(2023-2024)')
        self.assertIn('101st%20', il.ga_cookie(15, 101, 2019, 2020))
        self.assertIn('112th%20', il.ga_cookie(1, 112, 2041, 2042))


class TestFinishedSessions(unittest.TestCase):
    def test_from_not_read_and_from_list(self):
        import json
        import tempfile
        from unittest import mock
        old = {'sessions': [{'session_name': '103rd General Assembly (2023-2024)'},
                            {'session_name': '101st General Assembly (2019-2020)'}],
               'rules': {'sessions_not_read': ['101st General Assembly (2019-2020) (bill lists from /x)']}}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(vc, 'OUT', Path(d)):
            (Path(d) / 'IL.json').write_text(json.dumps(old), encoding='utf-8')
            self.assertEqual(il.finished_sessions(), {'103rd General Assembly (2023-2024)'})
            old['rules']['sessions_complete'] = ['102nd General Assembly (2021-2022)']
            (Path(d) / 'IL.json').write_text(json.dumps(old), encoding='utf-8')
            self.assertEqual(il.finished_sessions(), {'102nd General Assembly (2021-2022)'})


if __name__ == '__main__':
    unittest.main()
