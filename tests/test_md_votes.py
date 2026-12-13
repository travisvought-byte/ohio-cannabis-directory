"""Maryland votes from the General Assembly's floor and committee vote PDFs (pipeline/md_votes.py). No network.

The rows of the bill master list are trimmed from the real 2021RS file
(mgaleg.maryland.gov/2021RS/misc/billsmasterlist/legislation.json). The vote PDF text is made up in the layout of the
real records (headings "Voting Yea - n" ... "Excused (Absent) - n", the totals line, "SEQ NO.", "Calendar Date:",
"On Third Reading"; committee records with Name / Yea / Nay / Abstain / Excused / Absent columns and a Totals row),
as read from 2021RS/votes/senate/0107.pdf, 2023RS/votes/House/0996.pdf and 2021RS/votes_comm/sb0125_ehe.pdf."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.md_votes as md  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record  # noqa: E402

MASTER = json.dumps([
    {'BillNumber': 'CH0021', 'ChapterNumber': 'CH0021', 'CrossfileBillNumber': '',
     'Title': 'Criminal Procedure – Charge of Possession of Marijuana – Removal From Case Search', 'Status': '',
     'YearAndSession': '2021 Regular Session'},
    {'BillNumber': 'HB0232', 'ChapterNumber': '', 'CrossfileBillNumber': '',
     'Title': 'Maryland Agricultural Commission – Hemp Industry Member', 'Status': 'In the Senate - Hearing 3/17 at 1:00 p.m.',
     'YearAndSession': '2021 Regular Session'},
    {'BillNumber': 'SB0125', 'ChapterNumber': '', 'CrossfileBillNumber': '',
     'Title': 'State Board of Chiropractic Examiners - Sunset Extension', 'Status': 'Approved by the Governor',
     'YearAndSession': '2021 Regular Session'},
])

BILL_PAGE = """<dl><dt>Title</dt><dd>Maryland Agricultural Commission – Hemp Industry Member</dd></dl>
<table id="detailsHistory"><tbody>
<tr><td>House</td><td>1/13/2021</td><td></td><td>First Reading Environment and Transportation</td><td></td></tr>
<tr><td></td><td></td><td></td><td><a href="https://mgaleg.maryland.gov/2021RS/votes_comm/hb0232_env.pdf">Vote - House - Committee - Environment and Transportation</a></td><td></td></tr>
<tr><td>House</td><td>2/11/2021</td><td></td><td>Third Reading Passed <a href="/2021RS/votes/house/0123.pdf">(4-1)</a></td><td></td></tr>
</tbody></table>"""

FLOOR_HOUSE = """                                   Maryland House of Delegates
                                       2021 Regular Session
 SEQ NO. 123                                                Calendar Date: Feb 11, 2021 11:05 (AM)
 Presiding: Speaker                                        Legislative Date: Feb 11, 2021
                               On Third Reading
 Third Reading (HB) Calendar No.12  HB 232
 Delegate Fraser-Hidalgo
 Maryland Agricultural Commission – Hemp Industry Member

                4 Yeas   1 Nays   1 Not Voting   0 Excused   1 Absent

 Voting Yea - 4
 Speaker              Barnes, D.            Mireku-North
 Adams*
 Voting Nay - 1
 Barnes, B.
 Not Voting - 1        Excused from Voting - 0        Excused (Absent) - 1
 Clippinger                                            Guyton
                         COPY - * Indicates Vote Change
"""

FLOOR_SENATE_TIGHT = """                                   Senate of Maryland
                                       2021 Regular Session
 SEQ NO. 107                                                Calendar Date: Jan 29, 2021 12:54 (PM)
 Presiding: Mr. President                                  Legislative Date: Jan 29, 2021
                               On Third Reading
 SB 125 Third Reading (SB) Calendar No.1
                3 Yeas   0 Nays   0 Not Voting   0 Excused   1 Absent
 Voting Yea - 3
 Mr. President Eckardt Hershey
 Voting Nay - 0
 Not Voting - 0
 Excused from Voting - 0
 Excused (Absent) - 1
 King
                                           - COPY -
"""

FLOOR_BAD = FLOOR_SENATE_TIGHT.replace('Voting Yea - 3', 'Voting Yea - 4')

COMMITTEE = """                Environment and Transportation Committee
                Voting Record - 2021 Session
 Bill/Resolution Number: HB 232                       Vote Date: 2/4/2021
 Final Action: FAV
 Name                          Yea      Nay      Abstain     Excused    Absent
 Barve, K., Chair               X
 Stein, D., Vice Chair          X
 Adams, C.                               X
 Clippinger, L.                                                          X
 Totals                         2        1        0           0          1
"""


class MarylandVotes(unittest.TestCase):
    def test_master_list(self):
        bills = md.master_bills(MASTER)
        self.assertEqual([b['number'] for b in bills], ['HB0232'])  # chapter rows and non-cannabis titles left out
        self.assertEqual(bills[0]['session'], '2021 Regular Session')
        self.assertEqual(md.bill_display('HB0232'), 'HB 232')

    def test_session_codes(self):
        codes = md.session_codes('<a href="?ys=2024RS">x</a><option value="?ys=2021s1">', 2024)
        self.assertEqual(codes[0], '2024RS')
        self.assertIn('2021S1', codes)
        self.assertEqual(codes[-1], '2017RS')
        self.assertEqual(md.session_name('2021S1'), '2021 Special Session')

    def test_bill_page(self):
        url = 'https://mgaleg.maryland.gov/mgawebsite/Legislation/Details/hb0232?ys=2021RS'
        page = md.bill_page(BILL_PAGE, url)
        self.assertEqual(page['title'], 'Maryland Agricultural Commission – Hemp Industry Member')
        self.assertEqual(page['floor'], [('https://mgaleg.maryland.gov/2021RS/votes/house/0123.pdf', 'Third Reading Passed')])
        self.assertEqual(page['committee'], [('https://mgaleg.maryland.gov/2021RS/votes_comm/hb0232_env.pdf', 'H',
                                              'Environment and Transportation')])

    def test_floor_shared_heading_line(self):
        rc, problem = md.parse_floor(FLOOR_HOUSE, 'https://mgaleg.maryland.gov/2021RS/votes/house/0123.pdf')
        self.assertIsNone(problem)
        self.assertEqual((rc['chamber'], rc['date'], rc['seq'], rc['motion']), ('H', '2021-02-11', '123', 'On Third Reading'))
        got = dict(rc['votes'])
        self.assertEqual(got['Speaker'], 'Yea')
        self.assertEqual(got['Barnes, D.'], 'Yea')
        self.assertEqual(got['Adams'], 'Yea')
        self.assertEqual(got['Barnes, B.'], 'Nay')
        self.assertEqual(got['Clippinger'], 'Not voting')
        self.assertEqual(got['Guyton'], 'Absent')
        self.assertEqual(rc['vote_changes'], ['Adams'])
        self.assertEqual(rc['tally'], {'yea': 4, 'nay': 1, 'not_voting': 1, 'excused': 0, 'absent': 1})

    def test_floor_single_spaced_names(self):
        rc, problem = md.parse_floor(FLOOR_SENATE_TIGHT)
        self.assertIsNone(problem)
        self.assertEqual(rc['chamber'], 'S')
        self.assertEqual(sorted(n for n, v in rc['votes'] if v == 'Yea'), ['Eckardt', 'Hershey', 'Mr. President'])

    def test_floor_count_mismatch_is_skipped(self):
        rc, problem = md.parse_floor(FLOOR_BAD)
        self.assertIsNone(rc)
        self.assertIn('printed 4, read 3', problem)

    def test_committee(self):
        [(rc, problem)] = md.parse_committee(COMMITTEE)
        self.assertIsNone(problem)
        self.assertEqual((rc['date'], rc['bill'], rc['motion']), ('2021-02-04', 'HB 232', 'Final Action: FAV'))
        self.assertEqual([(n, v) for n, v, _ in rc['votes']],
                         [('Barve, K.', 'Yea'), ('Stein, D.', 'Yea'), ('Adams, C.', 'Nay'), ('Clippinger, L.', 'Absent')])
        bad = md.parse_committee(COMMITTEE.replace('Totals                         2', 'Totals                         3'))
        self.assertIsNone(bad[0][0])

    def test_committee_key_matches_floor(self):
        seen = {('H', 'Adams'), ('H', 'Barnes, B.'), ('H', 'Barnes, D.')}
        self.assertEqual(md.committee_key('H', 'Adams, C.', seen), 'Adams')
        self.assertEqual(md.committee_key('H', 'Barnes, D.', seen), 'Barnes, D.')
        self.assertEqual(md.committee_key('H', 'Barve, K.', seen), 'Barve, K.')

    def record(self):
        sname, code = '2021 Regular Session', '2021RS'
        common = {'session_name': sname, 'year_start': 2021, 'year_end': 2021, 'bill': 'HB 232',
                  'title': 'Maryland Agricultural Commission – Hemp Industry Member',
                  'bill_link': 'https://mgaleg.maryland.gov/mgawebsite/Legislation/Details/hb0232?ys=2021RS', 'status': None}
        people, rolls, seen = {}, [], set()
        rc, _ = md.parse_floor(FLOOR_HOUSE)
        votes = []
        for name, v in rc['votes']:
            key, p = md.person('H', name, sname, code)
            people.setdefault(key, p)
            seen.add(('H', name))
            votes.append((key, v))
        rolls.append({**common, 'date': rc['date'], 'chamber': 'H', 'committee': None, 'motion': rc['motion'],
                      'source': 'https://mgaleg.maryland.gov/2021RS/votes/house/0123.pdf', 'seq': rc['seq'], 'votes': votes,
                      'tally': rc['tally']})
        [(cv, _)] = md.parse_committee(COMMITTEE)
        votes = []
        for name, v, _role in cv['votes']:
            key, p = md.person('H', md.committee_key('H', name, seen), sname, '')
            people.setdefault(key, p)
            votes.append((key, v))
        rolls.append({**common, 'date': cv['date'], 'chamber': 'H', 'committee': 'Environment and Transportation',
                      'motion': cv['motion'], 'source': 'https://mgaleg.maryland.gov/2021RS/votes_comm/hb0232_env.pdf',
                      'seq': 1, 'votes': votes, 'tally': cv['tally'], 'passage': False})
        return build_record('MD', rolls, people, {'name': 'MGA', 'url': md.BASE, 'note': 'test'},
                            {'vote_codes': 'test', 'passage': 'test'})

    def test_record(self):
        rec = self.record()
        self.assertEqual(len(rec['bills']), 1)
        self.assertEqual(len(rec['roll_calls']), 2)
        floor = next(r for r in rec['roll_calls'] if r['desc'].startswith('Floor'))
        comm = next(r for r in rec['roll_calls'] if r['desc'].startswith('Committee'))
        self.assertTrue(floor['is_passage'])
        self.assertFalse(comm['is_passage'])
        self.assertEqual((floor['yea'], floor['nay'], floor['absent']), (4, 1, 1))
        self.assertTrue(all(v['vote_text'] in VOTE_TEXTS for r in rec['roll_calls'] for v in r['votes']))
        self.assertIn('MD-H-speaker-2021rs', rec['people'])
        self.assertEqual(rec['people']['MD-H-speaker-2021rs']['name'], 'Speaker (2021 Regular Session)')
        self.assertIn('MD-H-adams', {v['people_id'] for v in comm['votes']})  # committee 'Adams, C.' is floor 'Adams'
        self.assertIsNone(rec['people']['MD-H-adams']['party'])

    def test_page(self):
        html = vote_pages.state_body('MD', 'Maryland', self.record())
        self.assertIn('Hemp Industry Member', html)
        self.assertIn('mgaleg.maryland.gov', html)


class LiveCommitteeSheet(unittest.TestCase):
    """Layout of the live 2026 Economic Matters sheet for HB 622 (read December 13, 2026): the chair's row says
    "Chair generally does not vote", and "Vice Chair" wraps so the name cell ends in "Vice"."""
    TEXT = """Economic Matters Committee                             Bill/Resolution Number:                    HB 622
Voting Record - 2026 Regular Session                   Vote Date:                               3/13/2026
                                                       Final Action:                                FWA
          Name            Yea       Nay      Abstain     Excused         Absent      Amendment Numbers,
Valderrama, K., Chair                Chair generally does not vote
Charkoudian, L., Vice      \u2713
Turner, V.                 \u2713
Howard, S.                                                   \u2713
Wivell, W.                           \u2713
                 Totals    2          1        0            1             0
"""

    def test_chair_and_vice(self):
        rc, problem = md.parse_committee(self.TEXT)[0]
        self.assertIsNone(problem)
        self.assertEqual([(n, v) for n, v, _ in rc['votes']],
                         [('Charkoudian, L.', 'Yea'), ('Turner, V.', 'Yea'), ('Howard, S.', 'Excused'), ('Wivell, W.', 'Nay')])
        self.assertEqual(rc['votes'][0][2], 'Vice Chair')


if __name__ == '__main__':
    unittest.main()
