import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from pipeline import positions_ks as ks

FIX = Path(__file__).resolve().parent / 'fixtures/positions/ks'
SB135 = {'bill_number': 'SB 135', 'title': 'Creating the medical cannabis regulation act to regulate the cultivation',
         'session_name': '2023-2024 Regular Sessions', 'topic': 'adult-use',
         'state_link': 'https://www.kslegislature.gov/li/b2023_24/measures/sb135/'}
HB2563 = {'bill_number': 'HB 2563', 'title': 'Concerning the Kansas seed law and the commercial industrial hemp act',
          'session_name': '2021-2022 Regular Sessions', 'topic': 'hemp',
          'state_link': 'https://www.kslegislature.gov/li_2022/b2021_22/measures/hb2563/'}


def page(name):
    return (FIX / name).read_text(encoding='utf-8')


def find(rows, org, **kw):
    hits = [r for r in rows if r['organization'] == org and all(r[k] == v for k, v in kw.items())]
    return hits[0] if hits else None


class ParseNewSite(unittest.TestCase):
    def setUp(self):
        self.rows, self.seen, self.left = ks.parse(page('sb135_2023_24.html'), SB135['state_link'], SB135)

    def test_counts(self):
        self.assertEqual(self.seen, 86)
        self.assertEqual(len(self.rows), 38)
        self.assertEqual({r['position'] for r in self.rows}, {'Support', 'Oppose', 'Neutral'})

    def test_record_shape(self):
        r = find(self.rows, 'Kansas Catholic Conference')
        self.assertEqual(r['position'], 'Oppose')
        self.assertEqual(r['position_as_filed'], 'SB135 Opponent written only')
        self.assertEqual(r['appearance'], 'Written only')
        self.assertEqual(r['position_dates'], 'Mar 16, 2023')
        self.assertEqual(r['hearing_date'], '2023-03-16')
        self.assertEqual(r['committee'], 'Senate Committee on Federal and State Affairs')
        self.assertEqual(r['chamber'], 'Senate')
        self.assertEqual(r['committee_url'], 'https://www.kslegislature.gov/b2023_24/committees/ctte_s_fed_st_1/')
        self.assertEqual(r['witnesses'], [{'name': 'Nold, Lucrecia'}])
        self.assertTrue(r['documents'][0]['url'].startswith('https://www.kslegislature.gov/b2023_24/committees/testimony/pdf/?apn='))
        self.assertTrue(r['minutes_url'].startswith('https://www.kslegislature.gov/b2023_24/minutes/'))
        self.assertEqual((r['bill'], r['session'], r['topic']), ('SB 135', '2023-2024 Regular Sessions', 'adult-use'))
        self.assertEqual(r['source'], {'name': ks.SOURCE, 'url': SB135['state_link']})

    def test_positions_mapped(self):
        self.assertEqual(find(self.rows, 'Kansas Cannabis Industry Assoc.')['position'], 'Support')
        self.assertEqual(find(self.rows, 'Kansas Chamber')['position'], 'Neutral')
        self.assertEqual(find(self.rows, 'Kansas Chamber')['appearance'], 'Oral')

    def test_people_and_legislators_left_out(self):
        orgs = {r['organization'] for r in self.rows}
        for name in ('private citizen', 'Former State Senator', 'former State Representative', 'Kansas State Senator',
                     'Kansas Senator', 'Addictions Counselor', 'Office of the Revisor of Statutes'):
            self.assertNotIn(name, orgs)
        self.assertIn('Kansas Silver Haired Legislature', orgs)

    def test_same_organization_same_day_grouped(self):
        r = find(self.rows, 'Kansas Cannabis Coalition')
        self.assertEqual(len(r['documents']), 2)
        self.assertEqual(len(r['witnesses']), 2)


class ParseNewSiteTwoCommittees(unittest.TestCase):
    def test_hemp_bill(self):
        bill = dict(SB135, bill_number='HB 2168', title='Substitute for HB 2168 hemp', topic='hemp')
        rows, seen, left = ks.parse(page('hb2168_2023_24.html'), 'u', bill)
        self.assertEqual(seen, 33)
        self.assertEqual(len(rows), 8)
        self.assertEqual(find(rows, 'Kansas Bureau of Investigation')['position'], 'Oppose')
        self.assertEqual(len(find(rows, 'Kansans for Hemp', position='Support')['documents']), 5)
        orgs = {r['organization'] for r in rows}
        self.assertNotIn('Citizen', orgs)
        self.assertNotIn('Kansas House of Representatives District 77', orgs)
        self.assertNotIn('\u2014', orgs)


class ParseCurrentBiennium(unittest.TestCase):
    def test_2025_26(self):
        bill = {'bill_number': 'SB 248', 'title': 'Requiring criminal history record check information relating to hemp producers',
                'session_name': '2025-2026 Regular Sessions'}
        rows, seen, left = ks.parse(page('sb248_2025_26.html'), 'https://www.kslegislature.gov/li/b2025_26/measures/sb248/', bill)
        self.assertEqual((seen, left), (3, 2))
        self.assertEqual([(r['organization'], r['position'], r['hearing_date'], r['committee']) for r in rows],
                         [('KBI', 'Support', '2026-01-20', 'Senate Committee on Judiciary')])
        self.assertEqual(rows[0]['witnesses'], [{'name': 'Bob Stuart, Executive Officer'}])
        self.assertEqual(rows[0]['topic'], 'hemp')


class ParseOldArchive(unittest.TestCase):
    def test_2021_22(self):
        rows, seen, left = ks.parse(page('hb2563_2021_22_testimony.html'), 'u', HB2563)
        self.assertEqual(len(rows), 7)
        r = find(rows, 'Kansans for Hemp')
        self.assertEqual((r['position'], r['hearing_date'], r['committee']), ('Neutral', '2022-02-10', 'House Committee on Agriculture'))
        self.assertEqual(r['documents'][0]['url'],
                         'https://www.kslegislature.gov/li_2022/b2021_22/committees/ctte_h_agriculture_1/documents/testimony/20220210_07.pdf')
        self.assertIsNone(find(rows, 'Citizen'))
        self.assertIsNone(find(rows, 'private citizen'))

    def test_2017_18_misspelling_and_places(self):
        rows, _, _ = ks.parse(page('sb263_2017_18_testimony.html'), 'u', dict(HB2563, bill_number='SB 263'))
        self.assertEqual(find(rows, 'Association of Police Chiefs, Sheriffs, and Peace Officers')['position'], 'Neutral')
        self.assertEqual(find(rows, 'Heartland Tri-State Bank')['appearance'], 'Written only')
        orgs = {r['organization'] for r in rows}
        for place in ('Inman KS', 'Lawrence KS', 'Reno County KS', 'St Pete Beach FL', 'Kansas House of Representatives', 'Kansas Senate'):
            self.assertNotIn(place, orgs)
        self.assertEqual(len(rows), 16)

    def test_2017_18_blank_org(self):
        rows, _, _ = ks.parse(page('hb2566_2017_18_testimony.html'), 'u', dict(HB2563, bill_number='HB 2566'))
        self.assertEqual(sorted(r['organization'] for r in rows), ['Kansas ACLU', 'Kansas Sentencing Commission', 'Kansas Sentencing Commission'])

    def test_2019_20(self):
        rows, _, _ = ks.parse(page('hb2173_2019_20_testimony.html'), 'u', dict(HB2563, bill_number='HB 2173'))
        self.assertEqual(find(rows, 'KMC Brands')['position'], 'Neutral')
        self.assertEqual(len(rows), 4)


class Helpers(unittest.TestCase):
    def test_testimony_url(self):
        self.assertEqual(ks.testimony_url(HB2563), 'https://www.kslegislature.gov/li_2022/b2021_22/measures/HB2563/testimony')
        self.assertEqual(ks.testimony_url(SB135), SB135['state_link'])

    def test_bienniums(self):
        self.assertEqual(ks.new_bienniums(dt.date(2026, 12, 21)), [('b2025_26', 2025, 2026), ('b2023_24', 2023, 2024)])
        self.assertEqual(ks.new_bienniums(dt.date(2027, 1, 5))[0], ('b2027_28', 2027, 2028))

    def test_is_organization(self):
        for no in ('', 'private citizen', 'Concerned Citizen', 'Kansas State Senator', 'Representative', 'Legislature',
                   'Kansas House of Represenatives District 112', 'Revisor', 'Inman KS', 'Addictions Counselor', '\u2014'):
            self.assertFalse(ks.is_organization(no), no)
        for yes in ('Stand Up Kansas', 'Kansas ACLU', 'KDA', 'Ellis County Attorney', 'State of Kansas', 'Metrc'):
            self.assertTrue(ks.is_organization(yes), yes)


class FakeFetcher:
    def __init__(self, pages, fail=()):
        self.pages, self.fail, self.log = pages, set(fail), []

    def text(self, url, **kw):
        if url in self.fail or url not in self.pages:
            self.log.append({'url': url, 'tried_on': '2026-12-21', 'result': 'failed: HTTP Error 404'})
            raise OSError('HTTP Error 404')
        self.log.append({'url': url, 'read_on': '2026-12-21', 'bytes': len(self.pages[url])})
        return self.pages[url]


class EndToEnd(unittest.TestCase):
    def run_with(self, pages, api_pages=None):
        with tempfile.TemporaryDirectory() as d:
            votes = Path(d) / 'KS.json'
            votes.write_text(json.dumps({'bills': [SB135, HB2563]}), encoding='utf-8')
            return ks.positions(FakeFetcher(pages), FakeFetcher(api_pages or {}), today=dt.date(2026, 12, 21), votes_path=votes)

    def test_reads_votes_bills_and_api_bills(self):
        api_url = ks.API + 'measures/?biennium=b2025_26&limit=1000'
        api = {api_url: json.dumps({'next': None, 'results': [
            {'bill_no': 'HB2405', 'biennium': 'b2025_26', 'short_title': 'Enacting the adult use cannabis regulation act'},
            {'bill_no': 'HB2001', 'biennium': 'b2025_26', 'short_title': 'Taxpayer notification costs fund'}]})}
        pages = {SB135['state_link']: page('sb135_2023_24.html'),
                 ks.testimony_url(HB2563): page('hb2563_2021_22_testimony.html'),
                 'https://www.kslegislature.gov/li/b2025_26/measures/hb2405/': '<html>no testimony yet</html>'}
        out, attempts = self.run_with(pages, api)
        self.assertEqual(len(out), 45)
        read = [a['url'] for a in attempts if a.get('read_on')]
        self.assertEqual(read.index('https://www.kslegislature.gov/li/b2025_26/measures/hb2405/') <
                         read.index(SB135['state_link']), True)  # newest biennium first
        self.assertNotIn('https://www.kslegislature.gov/li/b2025_26/measures/hb2001/', read)
        self.assertTrue(any('left out' in (a.get('result') or '') for a in attempts))

    def test_nothing_readable(self):
        out, attempts = self.run_with({})
        self.assertIsNone(out)
        self.assertTrue(attempts)
        self.assertFalse(any(a.get('read_on') for a in attempts))


if __name__ == '__main__':
    unittest.main()
