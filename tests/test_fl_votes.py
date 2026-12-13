"""Florida votes from the Florida Senate's own bill pages and vote PDFs (pipeline/fl_votes.py). The bill page is trimmed
from a real page; the PDF texts and the list rows are made up in the same layout."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.fl_votes as fl  # noqa: E402
import vote_pages  # noqa: E402

FIX = ROOT / 'tests' / 'fixtures' / 'votes'
BILL_URL = 'https://www.flsenate.gov/Session/Bill/2017A/8A'


def read(name):
    return (FIX / name).read_text(encoding='utf-8')


class FloridaVotes(unittest.TestCase):
    def test_sessions(self):
        html = ('<select name="SessionYear" id="billYear"><option value="2027">2027</option><option value="2026O">2026 Org.</option>'
                '<option value="2026D">2026D</option><option value="2019I">2019 I</option><option value="2017A">2017A</option>'
                '<option value="2016">2016</option></select>')
        self.assertEqual(fl.session_codes(html, 2026), ['2027', '2026D', '2019I', '2017A'])
        self.assertEqual(fl.session_name('2017A'), '2017 Special Session A')
        self.assertEqual(fl.session_name('2024'), '2024 Regular Session')

    def test_list(self):
        rows, total, nxt = fl.parse_bill_list(read('fl_list_2017A.html'), '2017A')
        self.assertEqual(total, 13)
        self.assertEqual(rows[1], ('5A', 'HB 5A', 'Medical Use of Marijuana'))
        self.assertEqual([r[0] for r in rows if fl.CANNABIS.search(r[2])], ['5A', '8A'])
        self.assertEqual(nxt, 'https://www.flsenate.gov/Session/Bills/2017A?Chamber=both&PageNumber=2')

    def test_bill_page(self):
        page = fl.parse_bill_page(read('fl_bill_2017A_8A.html'), BILL_URL)
        self.assertEqual((page['bill'], page['title']), ('SB 8-A', 'Medical Use of Marijuana'))
        self.assertTrue(page['status'].startswith('6/28/2017 - Chapter No. 2017-232'))
        self.assertEqual([c['committee'] for c in page['committee']], ['Health Policy', 'Appropriations'])
        self.assertEqual(page['committee'][0]['url'],
                         'https://www.flsenate.gov/Session/Bill/2017A/8A/Vote/2017-06-08%200800AM~S00008A%20Vote%20Record.PDF')
        self.assertEqual(page['committee'][0]['date'], '2017-06-08')
        self.assertEqual(fl.printed_tally(page['committee'][1]['printed']), {'yea': 14, 'nay': 3})
        floor = page['floor']
        self.assertEqual([(v['chamber'], v['amendment']) for v in floor], [('S', True), ('S', False), ('H', False), ('S', False)])
        self.assertEqual(floor[2]['url'], 'https://www.flsenate.gov/Session/Bill/2017A/8A/Vote/HouseVote_s00008Ae2491.PDF')
        self.assertEqual(floor[1]['date'], '2017-06-09')

    def test_floor_pdf(self):
        rc, problem = fl.parse_floor(read('fl_floor_senate.txt'))
        self.assertIsNone(problem)
        self.assertEqual(rc['motion'], 'Third Reading')
        self.assertEqual(rc['presiding'], 'President Negron')
        self.assertEqual(rc['tally'], {'yea': 4, 'nay': 2, 'not_voting': 3})
        votes = {n: (d, v) for n, d, v in rc['votes']}
        self.assertEqual(len(votes), 9)  # the after-roll-call line is not read
        self.assertEqual(votes['Negron'], ('25', 'Yea'))
        self.assertEqual(votes['Rodriguez'], ('37', 'Excused'))
        self.assertEqual(votes['Benacquisto'], ('27', 'Abstain'))
        self.assertEqual(votes['Gibson'], ('6', 'Not voting'))
        bad = read('fl_floor_senate.txt').replace('Yeas - 4', 'Yeas - 5')
        rc, problem = fl.parse_floor(bad)
        self.assertIsNone(rc)
        self.assertIn('printed 5-2-3', problem)

    def test_committee_pdf(self):
        rc, problem = fl.parse_committee(read('fl_committee.txt'))
        self.assertIsNone(problem)
        self.assertEqual(rc['motion'], 'Favorable with 3 Amendments')
        self.assertEqual(rc['tally'], {'yea': 4, 'nay': 1})
        self.assertEqual(dict(rc['votes']), {'Bean': 'Yea', 'Book': 'Nay', 'Rader': 'Yea', 'Young': 'Yea', 'Grimsley': 'Yea'})
        rc, problem = fl.parse_committee(read('fl_committee.txt').replace('4    1    TOTALS', '5    1    TOTALS'))
        self.assertIsNone(rc)

    def record(self):
        page = fl.parse_bill_page(read('fl_bill_2017A_8A.html'), BILL_URL)
        base = {'session_name': '2017 Special Session A', 'year_start': 2017, 'year_end': 2017, 'bill': page['bill'],
                'title': page['title'], 'bill_link': BILL_URL, 'status': page['status']}
        rc, _ = fl.parse_floor(read('fl_floor_senate.txt'))
        people, vs = {}, []
        for name, district, vote in rc['votes']:
            key, p = fl.floor_person('S', name, district)
            people.setdefault(key, p)
            vs.append((key, vote))
        fv = page['floor'][1]
        rolls = [dict(base, date=fv['date'], chamber='S', committee=None, motion=rc['motion'], source=fv['url'],
                      seq='3', votes=vs, tally=rc['tally'], passage=not fv['amendment'])]
        cm, _ = fl.parse_committee(read('fl_committee.txt'))
        cv = page['committee'][0]
        rolls.append(dict(base, date=cv['date'], chamber='S', committee=cv['committee'], motion=cm['motion'], source=cv['url'],
                          seq='c1', votes=[('@' + n, v) for n, v in cm['votes']], tally=cm['tally'], passage=False))
        fl.link_committee_members(rolls, people)
        return fl.finish('FL', rolls, people, source={'name': 'The Florida Senate', 'url': fl.SITE, 'note': 'test'},
                         rules={'vote_codes': 'x', 'passage': 'y'}, log=[], complete={'2017 Special Session A'}, carried_dates={})

    def test_record_and_page(self):
        rec = self.record()
        self.assertEqual([b['bill_number'] for b in rec['bills']], ['SB 8-A'])
        self.assertEqual(rec['bills'][0]['state_link'], BILL_URL)
        floor = next(r for r in rec['roll_calls'] if r['desc'].startswith('Floor'))
        self.assertTrue(floor['is_passage'])
        self.assertEqual((floor['yea'], floor['nay'], floor['nv'], floor['excused'], floor['abstain']), (4, 2, 3, 1, 1))
        comm = next(r for r in rec['roll_calls'] if r['desc'].startswith('Committee'))
        self.assertFalse(comm['is_passage'])
        ids = {v['people_id'] for v in comm['votes']}
        self.assertIn('FL-S-bean-4', ids)  # linked to the one Senator Bean in the floor roll call
        self.assertIn('FL-S-grimsley', ids)  # no floor match: a key of its own, no district
        self.assertEqual(rec['people']['FL-S-negron-25']['district'], '25')
        self.assertIsNone(rec['people']['FL-S-negron-25']['party'])
        self.assertEqual(rec['complete_sessions'], ['2017 Special Session A'])
        html = vote_pages.state_body('FL', 'Florida', rec)
        self.assertIn('Medical Use of Marijuana', html)
        self.assertIn('flsenate.gov', html)

    def test_previous_round_trip(self):
        rec = self.record()
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'FL.json'
            p.write_text(json.dumps(rec), encoding='utf-8')
            rolls, people, _log, info = fl.previous('FL', {'2017 Special Session A'}, path=p)
            self.assertEqual(info['complete'], ['2017 Special Session A'])
            again = fl.finish('FL', rolls, people, source=rec['source'], rules={'vote_codes': 'x', 'passage': 'y'}, log=[],
                              complete=set(info['complete']), carried_dates=info['dataset_dates'])
        self.assertEqual([r['roll_call_id'] for r in again['roll_calls']], [r['roll_call_id'] for r in rec['roll_calls']])
        self.assertEqual(again['people'], rec['people'])
        self.assertEqual([r['is_passage'] for r in again['roll_calls']], [r['is_passage'] for r in rec['roll_calls']])


if __name__ == '__main__':
    unittest.main()
