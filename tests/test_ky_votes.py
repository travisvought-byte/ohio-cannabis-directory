"""Kentucky votes from the Legislative Record's vote history PDFs (pipeline/ky_votes.py), on the layout text of a real
vote history (23RS HB 360, apps.legislature.ky.gov/record/23RS/hb360/vote_history.pdf, first two roll calls) and
made-up rows in the same layout. No network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ky_votes as ky  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record, is_passage  # noqa: E402

PDF = 'https://apps.legislature.ky.gov/record/23rs/hb360/vote_history.pdf'
BILL = 'https://apps.legislature.ky.gov/record/23rs/hb360.html'
LAYOUT = """                                                Commonwealth of Kentucky
                                                 House of Representatives
                                                  2023 Regular Session

HB 360                         AN ACT relating to revenue.                                             RCS# 182
                                                                                                        3/8/2023
Pass                                                                                                 4:25:18 PM


              YEAS:   76

              NAYS:   17

       ABSTAINED:      0

   NOT VOTING:         7

YEAS : 76

Baker                      Dixon                   Heavrin                  Meredith      Riley
Banta                      Doan                    Hodgson                  Miles         Rudy
Bauman                     Dossett                 Huff T                   Moser         Sharp
Bentley                    Dotson                  Imes                     Neighbors     Smith
Blanton                    Elliott                 Jackson                  Nemes         Tate
Bowling                    Fister                  Johnson                  Osborne       Thomas
Branscum                   Flannery                Justice                  Palumbo       Timoney
Bratcher K.                Fleming                 Koch                     Petrie        Tipton
Bratcher S.                Frazier Gordon          Lawrence                 Pollock       Truett
Bray                       Freeland                Lewis D                  Pratt         Upchurch
Bridges                    Fugate                  Lewis S                  Proctor       Webber
Callaway                   Gooch                   Lockett                  Rabourn       Wesley
Calloway                   Hale                    Maddox                   Rawlings      Williams
Clines                     Hart                    McPherson                Raymer        Wilson
Decker                     Heath                   Meade                    Reed          Witten
Dietz

NAYS : 17

Aull                       Chester-Burton          Kulkarni                 Roberts       Swann
Bojanowski                 Gentry                  Raymond                  Stevenson C   Tackett Laferty
Brown                      Graham                  Roarx                    Stevenson P   Willner
Burke                      Grossberg

ABSTAINED : 0



NOT VOTING : 7

Duvall                     King                    McCool                   Stalker       White
Herron                     Massaroni

                                     COMMONWEALTH OF KENTUCKY SENATE
                                           2023 Regular Session


HB 360                       AN ACT relating to revenue.                               RSN# 2603
                                                                                       3/13/2023
PASS HB 360 w/ scs1 scta 1                                                             5:57:34 PM


            YEAS:   37

            NAYS:    0

         PASSES:     0

   NOT VOTING:       0

YEAS : 37

Berg                          Harper Angel                 Raque Adams   Turner
Boswell                       Higdon                       Schickel      Webb
Carpenter                     Howell                       Smith         West
Carroll                       Mays Bledsoe                 Southworth    Westerfield
ChambersArmstrong             McDaniel                     Stivers       Wheeler
Deneen                        Meredith                     Storm         Williams
Douglas                       Mills                        Thayer        Wilson
Funke Frommeyer               Neal                         Thomas        Wise
Girdler                       Nemes                        Tichenor      Yates
Givens

NAYS : 0



PASSES : 0



NOT VOTING : 0

"""

TITLES = ('<table><tr><th>Bill</th><th>Prime Sponsor</th><th>Title</th></tr>'
          '<tr><td><a href="https://apps.legislature.ky.gov/record/23rs/hb47.html">House Bill 47</a></td>'
          '<td><a href="https://legislature.ky.gov/Legislators/Pages/Legislator-Profile.aspx?DistrictNumber=40">N. Kulkarni</a></td>'
          '<td>AN ACT relating to cannabis.</td></tr>'
          '<tr><td><a href="hcr19.html">House Concurrent Resolution 19</a></td><td><a href="x">A. B</a></td>'
          '<td>A CONCURRENT RESOLUTION establishing a task force on medicinal cannabis.</td></tr>'
          '<tr><td><a href="hb1.html">House Bill 1</a></td><td>B. Reed</td><td>AN ACT relating to income taxation.</td></tr></table>')


class KentuckyVotes(unittest.TestCase):
    def parsed(self):
        out = ky.parse_vote_history(LAYOUT)
        self.assertEqual([p for _, p in out], [None, None])
        return [rc for rc, _ in out]

    def test_columns(self):
        house, senate = self.parsed()
        self.assertEqual((house['chamber'], house['number'], house['date'], house['motion']), ('H', '182', '2023-03-08', 'Pass'))
        self.assertEqual(house['tally'], {'yea': 76, 'nay': 17, 'abstain': 0, 'not_voting': 7})
        votes = dict(house['votes'])
        self.assertEqual(len(votes), 100)
        self.assertEqual(votes['Frazier Gordon'], 'Yea')
        self.assertEqual(votes['Bratcher K.'], 'Yea')
        self.assertEqual(votes['Tackett Laferty'], 'Nay')
        self.assertEqual(votes['Massaroni'], 'Not voting')
        self.assertEqual((senate['chamber'], senate['date'], senate['motion']), ('S', '2023-03-13', 'PASS HB 360 w/ scs1 scta 1'))
        self.assertEqual(len(senate['votes']), 37)
        self.assertEqual(dict(senate['votes'])['Harper Angel'], 'Yea')

    def test_unreadable_is_skipped(self):
        # a NAYS row whose names run together cannot be counted with certainty
        broken = LAYOUT.replace('Stevenson C   Tackett Laferty', 'Stevenson C Tackett Laferty')
        out = ky.parse_vote_history(broken)
        self.assertIsNone(out[0][0])
        self.assertIn('NAYS', out[0][1])
        self.assertIsNotNone(out[1][0])

    def test_titles_and_sessions(self):
        rows = ky.title_list(TITLES, 'https://apps.legislature.ky.gov/record/23rs/all_bills_resolutions_title.html')
        hits = [r for r in rows if ky.CANNABIS.search(r[2])]
        self.assertEqual([(ky.bill_number(p), u) for p, u, _ in hits],
                         [('HB 47', 'https://apps.legislature.ky.gov/record/23rs/hb47.html'),
                          ('HCR 19', 'https://apps.legislature.ky.gov/record/23rs/hcr19.html')])
        page = ('<table><tr><th>Last Action</th><td>03/30/23 signed by Governor</td></tr>'
                '<tr><th>Votes</th><td><a href="https://apps.legislature.ky.gov/record/23rs/hb47/vote_history.pdf">Vote History</a></td></tr></table>')
        self.assertEqual(ky.bill_page_info(page, BILL), ('https://apps.legislature.ky.gov/record/23rs/hb47/vote_history.pdf', '03/30/23 signed by Governor'))
        codes = ky.session_codes(['<a href="https://apps.legislature.ky.gov/record/22ss/record.html">'
                                  '<a href="https://apps.legislature.ky.gov/record/16rs/record.html">'], 2023)
        self.assertEqual(codes, ['23rs', '22ss', '22rs', '21rs', '20rs', '19rs', '18rs', '17rs'])
        self.assertEqual(ky.session_name('22ss'), '2022 Special Session')

    def record(self):
        rolls, people = ky.to_rolls(self.parsed(), '23rs', 'HB 360', 'AN ACT relating to revenue.', BILL, None, PDF)
        return build_record('KY', rolls, people, {'name': 'x', 'url': 'y', 'note': 'z'}, {'vote_codes': 'v', 'passage': 'p'})

    def test_record(self):
        rec = self.record()
        self.assertEqual(len(rec['roll_calls']), 2)
        self.assertTrue(all(r['is_passage'] for r in rec['roll_calls']))
        self.assertTrue(all(v['vote_text'] in VOTE_TEXTS for r in rec['roll_calls'] for v in r['votes']))
        h = next(r for r in rec['roll_calls'] if r['chamber'] == 'H')
        self.assertEqual((h['yea'], h['nay'], h['nv']), (76, 17, 7))
        self.assertEqual(h['source_file'], PDF)
        self.assertEqual(rec['bills'][0]['state_link'], BILL)
        p = rec['people']['KY-H-bratcher-k']
        self.assertEqual((p['name'], p['last_name'], p['party'], p['district']), ('Bratcher K.', 'Bratcher', None, None))
        self.assertIn('KY-S-harper-angel', rec['people'])
        for motion, passage in (('FINAL PASS HB 360 W/ fccr', True), ('Final Passage', True), ('Adopt House Floor Amendment 1', False)):
            self.assertEqual(is_passage(motion), passage, motion)

    def test_page(self):
        html = vote_pages.state_body('KY', 'Kentucky', self.record())
        self.assertIn('Frazier Gordon', html)
        self.assertIn('apps.legislature.ky.gov', html)


if __name__ == '__main__':
    unittest.main()
