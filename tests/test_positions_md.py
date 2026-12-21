"""Maryland committee witness lists -> organization positions (pipeline/positions_md.py).

Fixtures are the General Assembly's own witness list pages, read December 21, 2026 and trimmed to the header and the
witness table: SB 820 (2026, Finance and Health), HB 1 (2022, Judiciary and Finance) and HB 1643 (2026, no hearing)."""
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipeline import positions_md as md

FIX = Path(__file__).parent / 'fixtures/positions/md'


def page(name):
    return (FIX / f'{name}.html').read_text(encoding='utf-8')


SB820 = {'bill_number': 'SB 820', 'title': 'Alcohol, Tobacco, and Cannabis Commission - Unauthorized Consumable Products - '
         'Enforcement and Seizure', 'session_name': '2026 Regular Session', 'topic': 'hemp',
         'state_link': 'https://mgaleg.maryland.gov/mgawebsite/Legislation/Details/sb0820?ys=2026RS'}
HB1 = {'bill_number': 'HB 1', 'title': 'Constitutional Amendment - Cannabis - Adult Use and Possession',
       'session_name': '2022 Regular Session', 'topic': '',
       'state_link': 'https://mgaleg.maryland.gov/mgawebsite/Legislation/Details/hb0001?ys=2022RS'}
HB1643 = {'bill_number': 'HB 1643', 'title': 'Employment Discrimination - School Employees - Use of Cannabis',
          'session_name': '2026 Regular Session', 'topic': 'other',
          'state_link': 'https://mgaleg.maryland.gov/mgawebsite/Legislation/Details/hb1643?ys=2026RS'}
OLD = {'bill_number': 'SB 97', 'title': 'Cannabis', 'session_name': '2019 Regular Session', 'topic': 'other',
       'state_link': 'https://mgaleg.maryland.gov/mgawebsite/Legislation/Details/sb0097?ys=2019RS'}


def find(rows, org, committee=None):
    return [r for r in rows if r['organization'] == org and (committee is None or r['committee_code'] == committee)]


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.sb = md.parse(page('2026RS-SB0820'), 'u-sb', SB820)
        self.hb = md.parse(page('2022RS-HB0001'), 'u-hb', HB1)

    def test_positions_mapped_and_kept_as_filed(self):
        by_code = {r['position_as_filed']: r['position'] for r in self.sb + self.hb}
        self.assertEqual(by_code, {'FAV': 'Support', 'UNF': 'Oppose', 'FWA': 'Amend',
                                   'INFO': 'On (neither for nor against)'})
        reason = find(self.sb, 'Reason Foundation')[0]
        self.assertEqual((reason['position'], reason['position_as_filed']), ('On (neither for nor against)', 'INFO'))

    def test_committees_and_hearings(self):
        gkc = {r['committee_code']: r for r in find(self.sb, 'Global Kratom Coalition')}
        self.assertEqual(set(gkc), {'FIN', 'HLT'})
        self.assertEqual(gkc['FIN']['committee'], 'Finance')
        self.assertEqual(gkc['FIN']['position_as_filed'], 'FWA')
        self.assertEqual(gkc['FIN']['hearing_dates'], ['2026-03-05'])
        self.assertEqual(gkc['FIN']['position_dates'], '3/5/2026')
        self.assertEqual(gkc['HLT']['committee'], 'Health')
        self.assertEqual(gkc['HLT']['position_as_filed'], 'FAV')
        self.assertEqual(gkc['HLT']['hearing_times'], ['1:00:00 PM'])
        self.assertEqual({r['committee'] for r in self.hb}, {'Judiciary', 'Finance'})

    def test_witnesses_grouped_with_testimony(self):
        fin = find(self.sb, 'Global Kratom Coalition', 'FIN')[0]
        self.assertEqual([w['name'] for w in fin['witnesses']], ['Smith, Allison', 'Lowe, Matthew'])
        self.assertEqual(fin['witnesses'][1]['testimony'], 'Virtual - Oral Testimony')
        sam = find(self.hb, 'Smart Approaches to Marijuana (SAM, Inc.)')[0]
        self.assertEqual(len(sam['witnesses']), 2)
        self.assertEqual(sam['position'], 'Oppose')
        doc = find(self.sb, 'Reason Foundation')[0]['witnesses'][0]['documents'][0]
        self.assertTrue(doc['url'].startswith('https://mgaleg.maryland.gov/cmte_testimony/2026/fin/'))
        self.assertTrue(doc['title'])

    def test_people_and_legislators_left_out(self):
        orgs = {r['organization'] for r in self.sb + self.hb}
        self.assertNotIn('', orgs)
        self.assertNotIn('NA', orgs)
        names = {w['name'] for r in self.sb + self.hb for w in r['witnesses']}
        self.assertFalse({'Senator Hayes, Senator Hayes', 'Hayes, Antonio', 'Testimony, All', 'Blackwood, Troy'} & names)
        self.assertTrue(md.is_person('Alleva, Christopher', 'Chris Alleva'))
        self.assertTrue(md.is_person('Ernest, Michael', 'None'))
        self.assertTrue(md.is_person('Wilson, Delegate', 'Maryland General Assembly'))
        self.assertTrue(md.is_person('Cardin, Del. Jon', 'AMENDMENT'))
        self.assertTrue(md.is_person('Reddy, Anita', 'Parent'))
        self.assertFalse(md.is_person('Gordon, Dawn', 'MHAA'))
        self.assertFalse(md.is_person('Carrington, Darrell', 'Carrington & Associates, LLC'))
        self.assertFalse(md.is_person('Gefen, Lynn', 'TerrAscend'))

    def test_record_fields(self):
        r = find(self.sb, 'Vireo Health of Maryland')[0]
        for k in ('organization', 'bill', 'bill_title', 'topic', 'position', 'position_as_filed', 'position_dates',
                  'session', 'source', 'committee', 'witnesses', 'list_as_of', 'title_on_list'):
            self.assertIn(k, r)
        self.assertEqual(r['bill'], 'SB 820')
        self.assertEqual(r['topic'], 'hemp')
        self.assertEqual(r['session'], '2026 Regular Session')
        self.assertEqual(r['source'], {'name': md.SOURCE, 'url': 'u-sb'})
        self.assertEqual(r['list_as_of'], '12/21/2026 1:24:52 PM')
        self.assertTrue(r['title_on_list'].startswith('Alcohol, Tobacco, and Cannabis Commission'))

    def test_no_hearing_and_no_table(self):
        self.assertEqual(md.parse(page('2026RS-HB1643'), 'u', HB1643), [])
        self.assertIsNone(md.parse('<html><body>Please sign in</body></html>', 'u', HB1643))

    def test_committee_names_need_matching_letters(self):
        heard = [('Finance', '3/5/2026', '1:00:00 PM'), ('Health', '3/31/2026', '1:00:00 PM')]
        self.assertEqual(md.committee_names(['FIN', 'HLT'], heard), {'FIN': 'Finance', 'HLT': 'Health'})
        self.assertEqual(md.committee_names(['HLT', 'FIN'], heard), {})
        self.assertEqual(md.committee_names(['FIN'], heard), {})


class FakeFetcher:
    def __init__(self, *a, **k):
        self.urls = []

    def text(self, url):
        self.urls.append(url)
        if 'ys=2019RS' in url:
            raise urllib.error.HTTPError(url, 500, 'Internal Server Error', {}, None)
        name = url.split('?ys=')[1] + '-' + url.split('WitnessSignup/')[1].split('?')[0]
        return page(name)


class RunTest(unittest.TestCase):
    def run_with(self, bills, fetcher=FakeFetcher):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'MD.json'
            p.write_text(json.dumps({'bills': bills}), encoding='utf-8')
            with mock.patch.object(md, 'Fetcher', fetcher):
                return md.positions(votes_path=p)

    def test_reads_newest_first_and_skips_old_sessions(self):
        rows, attempts = self.run_with([HB1, OLD, HB1643, SB820])
        read = [a for a in attempts if a.get('read_on')]
        self.assertEqual([a['url'].split('WitnessSignup/')[1] for a in read],
                         ['SB0820?ys=2026RS', 'HB1643?ys=2026RS', 'HB0001?ys=2022RS'])
        old = [a for a in attempts if not a.get('read_on')]
        self.assertEqual(len(old), 1)
        self.assertTrue(old[0]['result'].startswith('not requested: witness list pages begin with the 2020 session'))
        self.assertEqual(len(rows), 14 + 29)

    def test_session_500_and_nothing_read(self):
        class Old(FakeFetcher):
            pass
        old2 = dict(OLD, state_link=OLD['state_link'].replace('sb0097', 'sb0098'))
        with mock.patch.object(md, 'FIRST_SESSION', 2018):
            rows, attempts = self.run_with([OLD, old2], Old)
        self.assertIsNone(rows)
        self.assertEqual(attempts[0]['result'], 'failed: HTTP 500')
        self.assertTrue(attempts[1]['result'].startswith('not requested'))

    def test_missing_votes_file(self):
        rows, attempts = md.positions(votes_path='/nonexistent/MD.json')
        self.assertIsNone(rows)
        self.assertIn('waiting', attempts[0]['result'])


if __name__ == '__main__':
    unittest.main()
