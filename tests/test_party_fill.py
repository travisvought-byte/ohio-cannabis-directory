"""Party fill from the Open States people dataset (pipeline/party_fill.py). Fixture people are made up in the
dataset's own YAML layout (github.com/openstates/people, data/<state>/legislature and retired). No network."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.party_fill as pf  # noqa: E402
import vote_pages  # noqa: E402

PEOPLE = ROOT / 'tests' / 'fixtures' / 'openstates' / 'people'


def record():
    people = {
        'FL-H-abruzzo': {'name': 'Abruzzo', 'last_name': 'Abruzzo', 'role': 'Rep', 'party': None, 'district': '81'},
        'FL-H-albritton': {'name': 'Albritton', 'last_name': 'Albritton', 'role': 'Rep', 'party': None, 'district': None},
        'FL-S-albritton': {'name': 'Albritton', 'last_name': 'Albritton', 'role': 'Sen', 'party': None, 'district': None},
        'FL-H-smith': {'name': 'Smith', 'last_name': 'Smith', 'role': 'Rep', 'party': None, 'district': None},
        'FL-H-smith-20': {'name': 'Smith', 'last_name': 'Smith', 'role': 'Rep', 'party': None, 'district': None},
        'FL-H-amesty': {'name': 'Amesty', 'last_name': 'Amesty', 'role': 'Rep', 'party': None, 'district': '12'},
        'FL-S-ortiz-y-pino': {'name': 'ORTIZ y PINO', 'last_name': 'ORTIZ y PINO', 'role': 'Sen', 'party': None, 'district': None},
        'FL-H-known': {'name': 'Known', 'last_name': 'Known', 'role': 'Rep', 'party': 'R', 'district': '1'},
    }
    def rc(d, ids):
        return {'date': d, 'votes': [{'people_id': i, 'vote_text': 'Yea'} for i in ids]}
    return {'state': 'FL', 'people': people, 'roll_calls': [
        rc('2017-03-01', ['FL-H-abruzzo', 'FL-H-albritton', 'FL-H-smith', 'FL-H-smith-20', 'FL-H-known']),
        rc('2021-03-01', ['FL-S-albritton', 'FL-S-ortiz-y-pino']),
        rc('2024-03-01', ['FL-H-amesty'])]}


class TestFill(unittest.TestCase):
    def test_fill(self):
        rec = record()
        people = pf.load_people(PEOPLE, 'FL')
        self.assertEqual(len(people), 6)
        filled, blank, ambiguous = pf.fill(rec, people)
        p = rec['people']
        self.assertEqual(p['FL-H-abruzzo']['party'], 'D')
        self.assertEqual(p['FL-H-albritton']['party'], 'R')
        self.assertEqual(p['FL-H-albritton']['district'], '56')  # blank district filled from the one seat held
        self.assertEqual(p['FL-S-albritton']['district'], '26')
        self.assertEqual(p['FL-S-ortiz-y-pino']['party'], 'D')  # multi-word surname, any case
        self.assertIsNone(p['FL-H-smith']['party'])  # two Smiths in the House then: left blank
        self.assertEqual(p['FL-H-smith-20']['party'], 'R')  # the district in the id settles it
        self.assertIsNone(p['FL-H-amesty']['party'])  # printed district 12 conflicts with the one seat held (45)
        self.assertEqual(p['FL-H-known']['party'], 'R')
        self.assertEqual((filled, ambiguous), (5, 1))
        self.assertEqual(p['FL-H-abruzzo']['party_source']['person'], 'ocd-person/aaaa-0002')

    def test_same_party_namesakes(self):
        rec = record()
        people = pf.load_people(PEOPLE, 'FL')
        for p in people:
            if p['name'] == 'Ann Smith':
                p['party'] = [{'name': 'Republican'}]  # both House Smiths now sat as Republicans
        filled, blank, ambiguous = pf.fill(rec, people)
        smith = rec['people']['FL-H-smith']
        self.assertEqual(smith['party'], 'R')
        self.assertIsNone(smith['district'])  # which Smith voted is still unknown, so no district
        self.assertEqual(sorted(smith['party_source']['people']), ['ocd-person/aaaa-0004', 'ocd-person/aaaa-0005'])
        self.assertIn('same party', smith['party_source']['match'])
        self.assertEqual((filled, ambiguous), (6, 0))

    def test_hints(self):
        self.assertEqual(pf.hints({'name': 'Adams, D.M.', 'last_name': 'Adams'}, 'VA-H-adams-dm'), ('Adams', 'd', None))
        self.assertEqual(pf.hints({'name': 'Adrienne Benavidez', 'last_name': None}, 'CO-H-x'), ('Benavidez', 'a', None))
        self.assertEqual(pf.hints({'name': 'Anderson (110th)', 'last_name': 'Anderson'}, 'MS-H-a'), ('Anderson', None, '110'))
        self.assertEqual(pf.hints({'name': 'Adams(LaNier)', 'last_name': 'Adams(LaNier)'}, 'ID-H-a'), ('Adams', None, None))

    def test_hints_initials(self):
        self.assertEqual(pf.hints({'name': 'Brown E', 'last_name': 'Brown E'}, 'NY-A-brown-e'), ('Brown', 'e', None))
        self.assertEqual(pf.hints({'name': 'Giglio JA', 'last_name': 'Giglio JA'}, 'NY-A-giglio-ja'), ('Giglio', 'j', None))
        self.assertEqual(pf.hints({'name': 'Stewart', 'last_name': 'Stewart'}, 'CO-H-stewart-k'), ('Stewart', 'k', None))
        self.assertEqual(pf.hints({'name': 'Lee', 'last_name': 'Lee'}, 'MN-H93-lee'), ('Lee', None, None))

    def test_joint_duplicate_and_cut_names(self):
        def person(pid, given, family, roles, party='Democratic'):
            return {'id': pid, 'name': f'{given} {family}', 'family': family, 'given': given, 'others': [],
                    'roles': roles, 'party': [{'name': party}]}
        people = [person('p1', 'Bob', 'Gardner', [{'type': 'upper', 'start_date': '2017-01-11', 'district': '12'}],
                         'Republican'),
                  person('p2', 'Helene', 'Weinstein', [{'type': 'lower', 'end_date': '2020-12-31', 'district': '41'}]),
                  person('p3', 'Helene', 'Weinstein', [{'type': 'lower', 'start_date': '1981-01-03', 'district': '41'}]),
                  person('p4', 'Karines', 'Chandler-Waterman', [{'type': 'lower', 'start_date': '2023-01-01'}])]
        rec = {'state': 'XX', 'people': {
            'XX-J-bob-gardner': {'name': 'Bob Gardner', 'last_name': None, 'role': 'Rep', 'party': None},
            'XX-A-weinstein': {'name': 'Weinstein', 'last_name': 'Weinstein', 'role': 'Assembly member', 'party': None},
            'XX-A-chandler-waterm': {'name': 'Chandler-Waterm', 'last_name': 'Chandler-Waterm',
                                     'role': 'Assembly member', 'party': None}},
            'roll_calls': [{'date': '2018-05-01', 'votes': [{'people_id': 'XX-J-bob-gardner'}, {'people_id': 'XX-A-weinstein'}]},
                           {'date': '2024-05-01', 'votes': [{'people_id': 'XX-A-chandler-waterm'}]}]}
        pf.fill(rec, people)
        p = rec['people']
        self.assertEqual((p['XX-J-bob-gardner']['party'], p['XX-J-bob-gardner']['role']), ('R', 'Sen'))
        self.assertEqual(p['XX-A-weinstein']['party'], 'D')
        self.assertEqual(p['XX-A-chandler-waterm']['party'], 'D')

    def test_short_role_dates_and_other_chamber(self):
        def person(pid, given, family, roles, party='Democratic'):
            return {'id': pid, 'name': f'{given} {family}', 'family': family, 'given': given, 'others': [],
                    'roles': roles, 'party': [{'name': party}]}
        people = [person('p1', 'Shelley', 'Mayer', [{'type': 'lower', 'start_date': '2013-01-01',
                                                     'end_date': '2016-12-31', 'district': '90'}]),
                  person('p2', 'Dalya', 'Attar', [{'type': 'upper', 'start_date': '2019-01-09', 'district': '41'}]),
                  person('p3', 'Ann', 'Miller', [{'type': 'lower', 'end_date': '2016-12-31'}]),
                  person('p4', 'Bo', 'Miller', [{'type': 'lower', 'start_date': '2019-01-01'}], 'Republican'),
                  person('p5', 'Cy', 'Kelly', [{'type': 'lower', 'end_date': '2010-12-31'}])]
        rec = {'state': 'XX', 'people': {
            'XX-A-mayer': {'name': 'Mayer', 'last_name': 'Mayer', 'role': 'Assembly member', 'party': None},
            'XX-H-attar': {'name': 'Attar', 'last_name': 'Attar', 'role': 'Rep', 'party': None},
            'XX-H-miller': {'name': 'Miller', 'last_name': 'Miller', 'role': 'Rep', 'party': None},
            'XX-H-kelly': {'name': 'Kelly', 'last_name': 'Kelly', 'role': 'Rep', 'party': None}},
            'roll_calls': [{'date': '2017-05-01', 'votes': [{'people_id': k} for k in
                                                            ('XX-A-mayer', 'XX-H-attar', 'XX-H-miller', 'XX-H-kelly')]}]}
        pf.fill(rec, people)
        p = rec['people']
        self.assertEqual(p['XX-A-mayer']['party'], 'D')
        self.assertIn('two years', p['XX-A-mayer']['party_source']['match'])
        self.assertEqual(p['XX-H-attar']['party'], 'D')
        self.assertIn('other chamber', p['XX-H-attar']['party_source']['match'])
        self.assertIsNone(p['XX-H-miller']['party'])  # two Millers within two years: left blank
        self.assertIsNone(p['XX-H-kelly']['party'])  # too far from the votes

    def test_main_and_page(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / 'FL.json'
            f.write_text(json.dumps(record()))
            pf.main(['--people', str(PEOPLE), str(f)])
            rec = json.loads(f.read_text())
            self.assertEqual(rec['party_source']['filled'], 5)
            html = pf.SOURCE['url'] in vote_pages.party_source(rec)
            self.assertTrue(html)
            self.assertEqual(vote_pages.party_source({}), '')


if __name__ == '__main__':
    unittest.main()
