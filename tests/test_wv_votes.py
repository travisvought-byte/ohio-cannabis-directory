"""West Virginia votes from the Legislature's Bill Status pages and roll call PDFs (pipeline/wv_votes.py), on the layout
text of a real House roll call (2017 RS SB 386, www.wvlegislature.gov/legisdocs/2017/RS/votes/house/00357.pdf), trimmed
rows of its real bill history page, and a Senate roll call in the layout the Senate PDFs print. No network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.wv_votes as wv  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record  # noqa: E402

HIST = 'https://www.wvlegislature.gov/Bill_Status/Bills_history.cfm?input=386&year=2017&sessiontype=RS&btype=bill'
HOUSE = """                       WEST VIRGINIA HOUSE OF DELEGATES

                   83rd Legislature - First Regular Session

SB 386                 Creating WV Medical Cannabis Act              RCS# 357
                                                                     4/04/2017
                                                                       1:20 PM



                                   PASSAGE

                YEAS: 76   NAYS: 24   NOT VOTING: 0       PASSED


YEAS: 76

Ambler              Evans, E.         Lane                 Pyles
Anderson            Ferro             Longstreth           Queen
Atkinson            Fleischauer       Love                 Robinson
Baldwin             Fluharty          Lovejoy              Rodighiero
Barrett             Folk              Lynch                Rowe
Bates               Hamilton          Marcum               Shott
Blair               Hamrick           Maynard              Sponaugle
Boggs               Hanshaw           McGeehan             Statler
Brewer              Harshbarger       Miley                Storch
Byrd                Hartman           Miller, C.           Thompson
Canestraro          Hicks             Miller, R.           Upson
Capito              Higginbotham      Moore                Wagner
Caputo              Hill              Moye                 Walters
Cowles              Hornbuckle        Nelson               Ward
Dean                Householder       Overington           Westfall
Diserio             Howell            Paynter              White
Eldridge            Iaquinta          Pethtel              Williams
Ellington           Isner             Phillips             Wilson
Espinosa            Kelly             Pushkin              Zatezalo


NAYS: 24

Arvon               Fast              Kessinger             Romine, R.
Butler              Foster, G.        Lewis                 Rowan
Cooper              Foster, N.        Martin                Sobonya
Criss               Frich             O'Neal                Summers
Deem                Gearheart         Rohrbach              Sypolt
Evans, A.           Hollen            Romine, C.            Speaker Armstead


NOT VOTING: 0

"""

SENATE = """Creating WV Medical Cannabis Act
SB 386
Wednesday, April 5, 2017
West Virginia Senate
Yea: 28 Nay: 6 Absent: 0 Excused: 0
Roll Call
4:31 PM
N AZINGER      Y KARNES       Y RUCKER
Y BEACH        Y MANN         Y SMITH
Y BLAIR        N MARONEY      Y STOLLINGS
N BOLEY        Y MAYNARD      Y SWOPE
Y BOSO         Y MILLER       Y SYPOLT
Y CLEMENTS     Y MULLINS      N TAKUBO
Y CLINE        Y OJEDA        Y TRUMP
Y FACEMIRE     Y PALUMBO      Y UNGER
Y FERNS        Y PLYMALE      N WELD
Y GAUNCH       Y PREZIOSO     Y WOELFEL
N HALL         Y ROMANO       Y MR PRESIDENT
Y JEFFRIES
Concur as Amended & Pass
SEQ. NO. 0389. RCS # 389
"""

HISTORY = """<tr>
    <td valign="top" class="nums"><strong>LAST ACTION:</strong></td>
            <td>
                <i>
                                    Effective Ninety Days from Passage - (July 5, 2017)
                </i>
            </td>
        </tr>
<tr>
    <td valign="top" class="nums"><strong>ROLL CALL VOTES:</strong></td>
    <td>
                    Senate - <a href="/legisdocs/2017/RS/votes/senate/03-29-0302.pdf">Passed Senate with amended title (Roll No. 302)</a><br>
                House - <a href="/legisdocs/2017/RS/votes/house/00273.pdf">Motion to dispense reference and read a 1st time  (Roll No. 273)</a><br>
                House - <a href="/legisdocs/2017/RS/votes/house/00330.pdf">Amendment rejected (Roll No. 330)</a><br>
                House - <a href="/legisdocs/2017/RS/votes/house/00357.pdf">Passed House (Roll No. 357)</a><br>
                    Senate - <a href="/legisdocs/2017/RS/votes/senate/04-05-0389.pdf">Senate amends House amendment and passed bill (Roll No. 389)</a><br>
                    House - <a href="/legisdocs/2017/RS/votes/house/00464.pdf">House concurred in Senate amendment and passed bill (Roll No. 464)</a><br>
      </td> </tr>
<tr id="act-18" class="actionrows chamber-house">
                  <td class="tdborder act-chamber">H</td>
                 <td class="tdborder act-url" data-comid='' data-com="">
                                                 <a class='billbundle' data-type='rol' href="/legisdocs/2017/RS/votes/house/00357.pdf">Passed House (Roll No. 357)</a>
                                         </td>
                 <td class="tdborder">04/04/17</td>
                <td class="tdborder">1278</td>
            </tr>
<tr id="act-14" class="actionrows chamber-senate">
                  <td class="tdborder act-chamber">S</td>
                 <td class="tdborder act-url" data-comid='' data-com="">
                                                 <a class='billbundle' data-type='rol' href="/legisdocs/2017/RS/votes/senate/04-05-0389.pdf">Senate amends House amendment and passed bill (Roll No. 389)</a>
                                         </td>
                 <td class="tdborder">04/05/17</td>
                <td class="tdborder">93-96</td>
            </tr>
"""

LIST = ('<table><tr><th>Bill</th><th>Title</th><th>Status</th></tr>'
        '<tr><td><a href="https://www.wvlegislature.gov/Bill_Status/Bills_history.cfm?input=386&amp;year=2017&amp;sessiontype=RS&amp;btype=bill" '
        'title="View the Bill History for Senate Bill 386">SB 386</a></td><td>Creating WV Medical Cannabis Act</td><td>Signed</td></tr>'
        '<tr><td><a href="Bills_history.cfm?input=1&amp;year=2017&amp;sessiontype=RS&amp;btype=bill">SB 1</a></td>'
        '<td>Establishing additional dedicated 911 fee</td><td>Pending</td></tr></table>')


class WestVirginiaVotes(unittest.TestCase):
    def test_house(self):
        rc, problem = wv.parse_house(HOUSE)
        self.assertIsNone(problem)
        self.assertEqual((rc['date'], rc['result']), ('2017-04-04', 'Passed'))
        self.assertEqual(rc['tally'], {'yea': 76, 'nay': 24, 'not_voting': 0})
        votes = dict(rc['votes'])
        self.assertEqual(len(votes), 100)
        self.assertEqual((votes['Evans, E.'], votes['Evans, A.'], votes["O'Neal"], votes['Speaker Armstead']), ('Yea', 'Nay', 'Nay', 'Nay'))

    def test_house_unreadable(self):
        rc, problem = wv.parse_house(HOUSE.replace('Romine, C.            Speaker Armstead', 'Romine, C. Speaker Armstead'))
        self.assertIsNone(rc)
        self.assertIn('NAYS', problem)

    def test_senate(self):
        rc, problem = wv.parse_senate(SENATE)
        self.assertIsNone(problem)
        self.assertEqual(rc['date'], '2017-04-05')
        self.assertEqual(rc['tally'], {'yea': 28, 'nay': 6, 'absent': 0, 'excused': 0})
        votes = dict(rc['votes'])
        self.assertEqual((votes['AZINGER'], votes['MR PRESIDENT'], votes['JEFFRIES']), ('Nay', 'Yea', 'Yea'))
        self.assertIsNone(wv.parse_senate(SENATE.replace('N WELD', 'X WELD'))[0])

    def test_history_and_list(self):
        items, status = wv.history_votes(HISTORY, HIST)
        self.assertEqual(status, 'Effective Ninety Days from Passage - (July 5, 2017)')
        self.assertEqual(len(items), 6)
        passed = [i for i in items if i[2] == 'Passed House'][0]
        self.assertEqual(passed, ('H', 'https://www.wvlegislature.gov/legisdocs/2017/RS/votes/house/00357.pdf', 'Passed House', '357', '2017-04-04'))
        self.assertEqual([wv.is_passage_label(i[2]) for i in items], [True, False, False, True, True, True])
        rows = wv.bill_list(LIST, 'https://www.wvlegislature.gov/Bill_Status/Bills_all_bills.cfm?year=2017&sessiontype=RS&btype=bill')
        self.assertEqual([r[0] for r in rows if wv.CANNABIS.search(r[2])], ['SB 386'])
        self.assertEqual(rows[0][1], HIST)
        self.assertEqual(wv.session_name(2020, '1X'), '2020 First Special Session')

    def record(self):
        rolls, people = [], {}
        for ch, text, url, motion in (('H', HOUSE, 'https://www.wvlegislature.gov/legisdocs/2017/RS/votes/house/00357.pdf', 'Passed House'),
                                      ('S', SENATE, 'https://www.wvlegislature.gov/legisdocs/2017/RS/votes/senate/04-05-0389.pdf',
                                       'Senate amends House amendment and passed bill')):
            rc, _ = (wv.parse_house if ch == 'H' else wv.parse_senate)(text)
            votes = []
            for name, vote in rc['votes']:
                key, p = wv.person(ch, name, '2017 Regular Session')
                people.setdefault(key, p)
                votes.append((key, vote))
            rolls.append({'session_name': '2017 Regular Session', 'year_start': 2017, 'year_end': 2017, 'bill': 'SB 386',
                          'title': 'Creating WV Medical Cannabis Act', 'bill_link': HIST, 'date': rc['date'], 'chamber': ch,
                          'committee': None, 'motion': motion, 'source': url, 'votes': votes, 'tally': rc['tally'],
                          'passage': wv.is_passage_label(motion)})
        return build_record('WV', rolls, people, {'name': 'x', 'url': 'y', 'note': 'z'}, {'vote_codes': 'v', 'passage': 'p'})

    def test_record(self):
        rec = self.record()
        self.assertEqual(len(rec['roll_calls']), 2)
        self.assertTrue(all(r['is_passage'] for r in rec['roll_calls']))
        self.assertTrue(all(v['vote_text'] in VOTE_TEXTS for r in rec['roll_calls'] for v in r['votes']))
        s = next(r for r in rec['roll_calls'] if r['chamber'] == 'S')
        self.assertEqual((s['yea'], s['nay']), (28, 6))
        self.assertIn('WV-H-armstead', rec['people'])
        self.assertEqual(rec['people']['WV-H-evans-e']['last_name'], 'Evans')
        self.assertEqual(rec['people']['WV-S-presiding-officer-2017-regular-session']['name'], 'MR PRESIDENT (2017 Regular Session)')

    def test_page(self):
        html = vote_pages.state_body('WV', 'West Virginia', self.record())
        self.assertIn('Creating WV Medical Cannabis Act', html)
        self.assertIn('wvlegislature.gov', html)


class RealSenateFile(unittest.TestCase):
    """pdftotext output of a real 2021 Senate roll call with proxy votes (MARTIN*) and MR PRESIDENT."""
    def test_proxy_and_president(self):
        from pathlib import Path
        from pipeline import wv_votes
        text = (Path(__file__).parent / 'fixtures/votes/wv_senate_2021_0184.txt').read_text()
        r, p = wv_votes.parse_senate(text)
        self.assertIsNone(p)
        self.assertEqual(r['tally'], {'yea': 26, 'nay': 8, 'absent': 0, 'excused': 0})
        self.assertIn(('MARTIN', 'Nay'), r['votes'])
        self.assertIn(('MR PRESIDENT', 'Yea'), r['votes'])


if __name__ == '__main__':
    unittest.main()
