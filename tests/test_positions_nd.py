"""North Dakota testimony positions (pipeline/positions_nd.py), on trimmed copies of the Legislature's own data files
(ndlegis.gov/api/assembly/<NN-YYYY>/data/testimony.json and bills.json, read December 21, 2026)."""
import datetime as dt
import json
import unittest
from pathlib import Path

from pipeline import positions_nd as nd

FIX = Path(__file__).resolve().parent / 'fixtures/positions/nd'


def load(name):
    return json.loads((FIX / name).read_text(encoding='utf-8'))


class FakeFetcher:
    """Serves the fixture files by URL; anything else fails like a missing file."""

    def __init__(self, files, fail=()):
        self.files, self.fail, self.urls = files, set(fail), []

    def get(self, url, **_kw):
        self.urls.append(url)
        for key, name in self.files.items():
            if key in url and url not in self.fail:
                return (FIX / name).read_bytes()
        raise RuntimeError(f'HTTP Error 404: Not Found ({url})')


FILES = {'69-2025/data/bills': 'bills-69-2025.json', '69-2025/data/testimony': 'testimony-69-2025.json',
         '68-2023/data/bills': 'bills-68-2023.json', '68-2023/data/testimony': 'testimony-68-2023.json',
         '67-2021/data/testimony': 'testimony-67-2021.json'}
DAY = dt.date(2026, 12, 21)


class Assemblies(unittest.TestCase):
    def test_newest_first_from_2021(self):
        self.assertEqual(nd.assemblies(DAY), ['69-2025', '68-2023', '67-2021'])
        self.assertEqual(nd.assemblies(dt.date(2027, 1, 5))[0], '70-2027')


class Picking(unittest.TestCase):
    def test_cannabis_bills_by_session(self):
        picked = nd.cannabis_bills(load('bills-69-2025.json'), [])
        self.assertIn(('202501', 'HB 1596'), picked)
        self.assertIn(('202501', 'SB 2294'), picked)
        self.assertNotIn(('202501', 'HB 1164'), picked)  # 2025's HB 1164 is a special-education bill
        old = nd.cannabis_bills(load('bills-68-2023.json'), [])
        self.assertIn(('202301', 'HB 1164'), old)  # 2023's HB 1164 is the cannabinoid edibles bill
        self.assertNotIn(('202301', 'SB 2294'), old)
        self.assertEqual(picked[('202501', 'HB 1596')]['session_name'], '2025 Regular Session')

    def test_votes_file_topic_wins(self):
        votes = [{'bill_number': 'HB 1596', 'session_name': '2025 Regular Session', 'topic': 'decrim', 'title': 'x'}]
        picked = nd.cannabis_bills(load('bills-69-2025.json'), votes)
        self.assertEqual(picked[('202501', 'HB 1596')]['topic'], 'decrim')
        self.assertEqual(picked[('202501', 'HB 1596')]['matched_on'], 'votes file')


class Organizations(unittest.TestCase):
    def test_people_and_legislators_left_out(self):
        for org in ('', 'Self', 'N/A', 'Private Landowner', 'Legislative Assembly', 'Legislative Assembly District 11',
                    'ND Legislature', 'ND State Legislator', 'ND State Senate', 'House Human Services Committee'):
            self.assertFalse(nd.is_organization(org), org)
        self.assertFalse(nd.is_organization('Gail Pederson', 'Gail Pederson'))
        for org in ('Marijuana Policy Project', 'Office of Attorney General', 'Pure Dakota Health LLC', 'House of Hope'):
            self.assertTrue(nd.is_organization(org), org)


class Parse(unittest.TestCase):
    def setUp(self):
        url = nd.BASE.format('69-2025', 'testimony')
        self.rows, self.skipped = nd.parse(load('testimony-69-2025.json'), nd.cannabis_bills(load('bills-69-2025.json'), []), url)

    def test_record_shape_and_mapping(self):
        mpp = [r for r in self.rows if r['organization'] == 'Marijuana Policy Project']
        self.assertEqual(len(mpp), 1)
        r = mpp[0]
        self.assertEqual((r['bill'], r['position'], r['position_as_filed']), ('HB 1596', 'Support', 'In Favor'))
        self.assertEqual(r['position_dates'], '2025-02-17')
        self.assertEqual(r['committee'], 'House Judiciary')
        self.assertEqual(r['session'], '2025 Regular Session')
        self.assertEqual(r['witnesses'], [{'name': 'Bridget L. Spiddle', 'role': 'State Policies', 'city': 'Tampa, FL'}])
        self.assertEqual(r['documents'][0]['testimony_id'], 37755)
        self.assertTrue(r['documents'][0]['document_url'].startswith('https://ndlegis.gov/assembly/69-2025/testimony/'))
        self.assertEqual(r['source']['url'], 'https://ndlegis.gov/api/assembly/69-2025/data/testimony.json')
        self.assertTrue(r['topic'])
        opp = {(x['organization'], x['bill']): x['position'] for x in self.rows}
        self.assertEqual(opp[('Chiefs of Police Association of North Dakota', 'HB 1596')], 'Oppose')
        self.assertEqual(opp[('ND Medical Association', 'SB 2294')], 'Oppose')
        self.assertEqual(opp[('Office of Attorney General', 'HB 1203')], 'Neutral')

    def test_same_person_same_hearing_is_one_position(self):
        pure = [r for r in self.rows if r['organization'] == 'Pure Dakota Health LLC']
        hearings = sorted(r['hearing']['id'] for r in pure)
        self.assertEqual(len(hearings), len(set(hearings)))
        self.assertTrue(any(len(r['documents']) == 2 for r in pure))

    def test_only_organizations_on_cannabis_bills(self):
        orgs = {r['organization'] for r in self.rows}
        self.assertFalse(orgs & {'', 'Legislative Assembly', 'Legislative Assembly District 11', 'ND Legislature',
                                 'ND State Legislator'})
        self.assertNotIn('Fargo Public Schools', orgs)  # testimony on 2025's HB 1164, not a cannabis bill
        self.assertGreater(self.skipped['legislator'], 0)
        self.assertGreater(self.skipped['no organization'], 0)


class Run(unittest.TestCase):
    def test_reads_every_biennium(self):
        f = FakeFetcher(FILES)
        ps, att = nd.positions(fetcher=f, today=DAY)
        self.assertTrue(all(u.startswith('https://ndlegis.gov/api/assembly/') for u in f.urls))
        self.assertEqual(len(f.urls), 6)
        read = [a['url'] for a in att if a.get('read_on')]
        self.assertIn('https://ndlegis.gov/api/assembly/68-2023/data/testimony.json', read)
        sessions = {p['session'] for p in ps}
        self.assertEqual(sessions, {'2025 Regular Session', '2023 Regular Session'})
        self.assertIn('Dakota Resource Council', {p['organization'] for p in ps})
        self.assertFalse([p for p in ps if p['session_id'] == '202101'])  # 2021-22 entries carry no organization
        self.assertTrue(all(p['position'] in ('Support', 'Oppose', 'Neutral') for p in ps))

    def test_no_file_read_keeps_previous_data(self):
        ps, att = nd.positions(fetcher=FakeFetcher({}), today=DAY)
        self.assertIsNone(ps)
        self.assertTrue(att and all(a.get('tried_on') for a in att))

    def test_bill_file_failure_falls_back_to_votes_file(self):
        f = FakeFetcher(FILES, fail={nd.BASE.format('69-2025', 'bills')})
        ps, att = nd.positions(fetcher=f, today=DAY)
        failed = [a for a in att if a.get('tried_on')]
        self.assertTrue(failed and 'data/state-votes/ND.json' in failed[0]['result'])
        self.assertIsNotNone(ps)


if __name__ == '__main__':
    unittest.main()
