"""Iowa votes from the Legislature's Floor Votes on Bills page (pipeline/ia_votes.py). The list page is a trimmed
copy of the real page (tests/fixtures/votes/ia_floorvotes_ga90_s2.html). The House record follows the real record of
HF 2605 (90th GA, House sequence 182, March 12, 2024); the Senate record is a shortened made-up one in the layout of
the real Senate record of HF 2605 (sequence 148). No network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ia_votes as ia  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record  # noqa: E402

LIST_URL = 'https://www.legis.iowa.gov/legislation/findLegislation/floorVotes?ga=90&session=2&chamberID=H'
PAGE = (ROOT / 'tests' / 'fixtures' / 'votes' / 'ia_floorvotes_ga90_s2.html').read_text(encoding='utf-8')

HOUSE = """                     IOWA HOUSE OF REPRESENTATIVES
                    2nd Session 90th General Assembly
SEQUENCE NO. 182                 HF 2605                    DATE: March 12, 2024
amended HOLT of Crawford                                    TIME: 5:22 PM
                      Consumable Hemp Regulations
                              As Amended
                                PASSED
AYES - 79
(D) Abdul-Samad          (R) Golding              (D) Nielsen
(D) Amos Jr.             (R) Graber               (R) Nordman
(R) Andrews              (R) Gustafson            (R) Osmundson
(D) Baeth                (R) Gustoff              (R) Rinker
(D) Bagniewski           (R) Harris               (D) Scheetz
(R) Bergan               (R) Henderson            (R) Sexton
(R) Best                 (R) Holt                 (R) Sherman
(R) Bloomingdale         (R) Hora                 (R) Sieck
(R) Boden                (R) Ingels               (R) Siegrist
(R) Bossman              (D) Isenhart             (R) Sorensen
(R) Bradley              (D) James                (R) Stoltenberg
(D) Brown-Powers         (R) Jeneary              (R) Stone
(D) Buck                 (R) Johnson              (R) Thompson, M.
(D) Cahill               (R) Jones                (R) Thompson, P.
(R) Carlson              (D) Judge                (R) Thomson, C.
(R) Collins              (R) Kaufmann             (D) Turek
(D) Cooling              (R) Kniff McCulla        (R) Vondran
(R) Determann            (R) Latham               (R) Wheeler
(R) Deyoe                (D) Levin                (R) Wills, J.
(R) Dieken               (R) Lohse                (R) Wilz, H.
(R) Dunwell              (R) Lundgren             (R) Windschitl
(D) Ehlert               (D) Matson               (R) Wood
(R) Fisher               (R) Meggers              (R) Wulf
(R) Fry                  (R) Mohr, G.             (R) Young
(R) Gehlbach             (R) Mommsen              (D) Zabner
(R) Gerhold              (R) Moore, T.            (R) Grassley
(D) Gjerde
NAYS - 16
(R) Cisneros             (D) Kurth                (R) Shipley
(D) Forbes               (D) Madison              (D) Srinivas
(D) Gaines               (R) Meyer, A.            (D) Staed
(R) Hayes                (D) Meyer, B.            (D) Steckman
(D) Jacoby               (D) Olson                (D) Wilburn
(D) Kressig
ABSENT OR NOT VOTING - 5
(D) Croken               (D) Scholten             (D) Wilson
(D) Konfrst              (D) Wessel-Kroeschell
RULE 76 - 0
(D)
PRESIDING - Grassley
SPEAKER - Grassley
"""

SENATE = """                              I O W A   S E N A T E
                              90th GENERAL ASSEMBLY
                              2024 REGULAR SESSION
SEQUENCE NO. 148                 HF 2605                    DATE: 04/02/2024
by PUBLIC SAFETY                                            TIME: 12:45 PM
                             Hemp Regulation
                            RECORD ROLL CALL
YEAS - 6
Alons          Driscoll       Lofgren        Sinclair
Bousselot      Taylor, J.
NAYS - 2
Bisignano      Petersen
PRESENT - 0
ABSENT OR NOT VOTING - 0
EXCUSED - 1
Wahls
"""


class TestList(unittest.TestCase):
    def test_sessions_and_rows(self):
        self.assertTrue(ia.is_list_page(PAGE))
        sessions = ia.sessions_of(PAGE)
        self.assertEqual(sessions[0], (91, 2, 2026))
        self.assertIn((88, 1, 2019), sessions)
        self.assertEqual(ia.selected_session(PAGE), (90, 2))
        rows = ia.floor_list(PAGE, LIST_URL)
        self.assertEqual(len(rows), 3)
        hemp = [r for r in rows if ia.CANNABIS.search(r['title'])]
        self.assertEqual({(r['bill'], r['chamber']) for r in hemp}, {('HF 2605', 'H'), ('HF 2605', 'S')})
        h = next(r for r in hemp if r['chamber'] == 'H')
        self.assertEqual(h['vote_url'], 'https://www.legis.iowa.gov/legislation/findLegislation/floorVotes'
                                        '?action=result&calendarItemID=17405&useFile=true&chamberID=H')
        self.assertEqual(h['bill_link'], 'https://www.legis.iowa.gov/legislation/BillBook?ga=90&ba=HF%202605')
        self.assertEqual(h['list_tally'], {'yea': 79, 'nay': 16, 'absent_or_not_voting': 5})
        self.assertNotIn('<a', h['title'])


class TestRecords(unittest.TestCase):
    def test_house(self):
        rc, problem = ia.parse_record(HOUSE, 'H')
        self.assertIsNone(problem)
        self.assertEqual(rc['date'], '2024-03-12')
        self.assertEqual(rc['seq'], '182')
        self.assertEqual(rc['result'], 'PASSED')
        self.assertEqual(rc['tally'], {'yea': 79, 'nay': 16, 'absent_or_not_voting': 5, 'rule_76': 0})
        votes = dict(rc['votes'])
        self.assertEqual(len(votes), 100)
        self.assertEqual(votes['H-holt'], 'Yea')
        self.assertEqual(votes['H-kniff-mcculla'], 'Yea')
        self.assertEqual(votes['H-meyer-a'], 'Nay')
        self.assertEqual(votes['H-wessel-kroeschell'], 'Not voting')
        self.assertEqual(rc['people']['H-thompson-m']['party'], 'R')
        self.assertEqual(rc['people']['H-thompson-m']['last_name'], 'Thompson')
        self.assertNotIn('H-grassley-presiding', votes)

    def test_senate(self):
        rc, problem = ia.parse_record(SENATE, 'S')
        self.assertIsNone(problem)
        self.assertEqual(rc['date'], '2024-04-02')
        votes = dict(rc['votes'])
        self.assertEqual(len(votes), 9)
        self.assertEqual(votes['S-taylor-j'], 'Yea')
        self.assertEqual(votes['S-wahls'], 'Excused')
        self.assertIsNone(rc['people']['S-alons']['party'])
        # single-spaced text (an HTML record) still reads when the count matches
        flat = SENATE.replace('Alons          Driscoll       Lofgren        Sinclair', 'Alons Driscoll Lofgren Sinclair')
        self.assertIsNotNone(ia.parse_record(flat, 'S')[0])

    def test_count_mismatch_skipped(self):
        bad = HOUSE.replace('NAYS - 16', 'NAYS - 17')
        rc, problem = ia.parse_record(bad, 'H')
        self.assertIsNone(rc)
        self.assertIn('NAYS', problem)
        self.assertIsNone(ia.parse_record('nothing here', 'H')[0])


class TestRecord(unittest.TestCase):
    def test_build_and_render(self):
        rows = {r['chamber']: r for r in ia.floor_list(PAGE, LIST_URL) if ia.CANNABIS.search(r['title'])}
        rolls, people = [], {}
        for ch, text in (('H', HOUSE), ('S', SENATE)):
            parsed, _ = ia.parse_record(text, ch)
            people.update(parsed['people'])
            rolls.append(ia.to_roll(rows[ch], parsed, 90, 2, 2024))
        rec = build_record('IA', rolls, people, ia.SOURCE, ia.RULES)
        self.assertEqual(len(rec['bills']), 1)
        self.assertEqual(len(rec['roll_calls']), 2)
        self.assertTrue(all(r['is_passage'] for r in rec['roll_calls']))
        self.assertEqual(rec['sessions'][0]['session_name'], '2024 Session (General Assembly 90, Session 2)')
        h = next(r for r in rec['roll_calls'] if r['chamber'] == 'H')
        self.assertEqual((h['yea'], h['nay'], h['nv']), (79, 16, 5))
        self.assertTrue(h['passed'])
        self.assertTrue(all(v['vote_text'] in VOTE_TEXTS for r in rec['roll_calls'] for v in r['votes']))
        self.assertIn('vote_codes', rec['rules'])
        html = vote_pages.state_body('IA', 'Iowa', rec)
        self.assertIn('Iowa', html)
        self.assertIn('HF 2605', html)


if __name__ == '__main__':
    unittest.main()
