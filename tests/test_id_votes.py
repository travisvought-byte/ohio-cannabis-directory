"""Idaho votes from the Legislature's session pages (pipeline/id_votes.py), on three rows trimmed from the real 2023
minidata page and a bill page in the real layout carrying the real H0095 (2023) history text. No network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.id_votes as idv  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record  # noqa: E402

FIX = ROOT / 'tests' / 'fixtures' / 'votes'
URL = 'https://legislature.idaho.gov/sessioninfo/2023/legislation/H0095/'


class IdahoVotes(unittest.TestCase):
    def rolls(self):
        html = (FIX / 'id_bill_2023_H0095.html').read_text(encoding='utf-8')
        title = idv.description(html)
        return idv.bill_rolls(html, '2023', '2023 Regular Session', 2023, 'H0095', title, 'LAW', URL)

    def record(self):
        rolls, _ = self.rolls()
        people = {}
        for rc in rolls:
            votes = []
            for nm, v in rc['votes']:
                key, p = idv.person(rc['chamber'], nm, rc['session_name'])
                people.setdefault(key, p)
                votes.append((key, v))
            rc['votes'] = votes
        return build_record('ID', rolls, people, source={'name': 'Idaho Legislature', 'url': idv.SITE, 'note': 'test'},
                            rules={'vote_codes': 'test', 'passage': 'test'})

    def test_bill_list(self):
        bills = idv.bill_list((FIX / 'id_minidata_2023.html').read_text(encoding='utf-8'), '2023')
        self.assertEqual([b[0] for b in bills], ['H0094', 'H0095', 'S1099'])
        self.assertEqual(bills[1], ('H0095', 'Animal remedies, hemp', 'LAW'))
        self.assertEqual([b[0] for b in bills if idv.CANNABIS.search(b[1])], ['H0095'])
        self.assertTrue(idv.MAYBE.search('Controlled substances'))

    def test_rolls(self):
        rolls, problems = self.rolls()
        self.assertEqual(len(rolls), 2)
        self.assertEqual(len(problems), 1)  # the made-up reconsider vote does not add up and is skipped
        self.assertIn('printed', problems[0])
        house, senate = rolls
        self.assertEqual((house['chamber'], house['date'], house['tally']), ('H', '2023-02-17', {'yea': 68, 'nay': 2, 'absent': 0}))
        self.assertEqual((senate['chamber'], senate['date'], senate['tally']), ('S', '2023-03-09', {'yea': 24, 'nay': 11, 'absent': 0}))
        self.assertTrue(house['passage'] and senate['passage'])
        self.assertEqual(house['motion'], 'Read Third Time in Full')
        self.assertTrue(rolls[0]['title'].startswith('COMMERCIAL FEED'))
        self.assertTrue(all(v in VOTE_TEXTS for rc in rolls for _, v in rc['votes']))
        self.assertIn(('Crane(13)', 'Nay'), house['votes'])

    def test_parse_vote_blank_and_paired(self):
        rc, problem = idv.parse_vote('Read third time in full -- FAILED - 1-2-1 AYES -- Smith NAYS -- Jones, Doe '
                                     'Absent and excused -- Roe Paired Votes: Aye - Smith Nay - Jones (Pair enumerated in roll call above.)')
        self.assertIsNone(problem)
        self.assertEqual(rc['votes'], [('Smith', 'Yea'), ('Jones', 'Nay'), ('Doe', 'Nay'), ('Roe', 'Absent')])
        self.assertEqual(rc['result'], 'Failed')
        self.assertEqual(idv.parse_vote('Reported Printed and Referred to Agricultural Affairs'), (None, None))

    def test_people(self):
        rec = self.record()
        self.assertEqual(rec['people']['ID-H-dixon-d1']['district'], '1')
        self.assertEqual(rec['people']['ID-H-crane-d12']['name'], 'Crane')
        self.assertIn('ID-H-presiding-officer-2023-regular-session', rec['people'])
        self.assertIsNone(rec['people']['ID-S-dunn-carlson']['district'])
        self.assertEqual(len(rec['roll_calls']), 2)
        self.assertEqual(sum(r['is_passage'] for r in rec['roll_calls']), 2)
        self.assertEqual(rec['bills'][0]['state_link'], URL)

    def test_page(self):
        html = vote_pages.state_body('ID', 'Idaho', self.record())
        self.assertIn('COMMERCIAL FEED', html)
        self.assertIn('legislature.idaho.gov', html)


if __name__ == '__main__':
    unittest.main()
