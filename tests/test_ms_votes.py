"""Mississippi votes from the Legislature's bill status files (pipeline/ms_votes.py), on trimmed real files: the 2022
all-measures list (billstatus.ls.state.ms.us/2022/pdf/all_measures/allmsrs.xml), SB 2095's history
(/2022/pdf/history/SB/SB2095.xml) and the text of a House amendment roll call (/2022/pdf/votes/house/0160002.pdf),
plus made-up roll calls in the same layout. No network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ms_votes as ms  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record  # noqa: E402

LIST_URL = 'https://billstatus.ls.state.ms.us/2022/pdf/all_measures/allmsrs.xml'
HIST_URL = 'https://billstatus.ls.state.ms.us/2022/pdf/history/SB/SB2095.xml'
ALL = """<LASTACTION>
	<FORMATSESSION>2022 Regular Session</FORMATSESSION>
	<MSRGROUP>
		<MEASURE>HB   1</MEASURE>
		<MEASURELINK>../../../documents/2022/pdf/HB/0001-0099/HB0001IN.pdf</MEASURELINK>
		<SHORTTITLE>Use of technology portals by those on probation/parole; require MDOC to implement certain rules regarding.</SHORTTITLE>
		<AUTHOR>Bell (65th)</AUTHOR>
		<AUTHORLINK>../House_authors/Bell_(65th).xml</AUTHORLINK>
		<ACTION>02/01 (H) Died In Committee</ACTION>
		<ACTIONLINK>../history/HB/HB0001.xml</ACTIONLINK>
		<FLAGS>   </FLAGS>
	</MSRGROUP>
	<MSRGROUP>
		<MEASURE>HB1007</MEASURE>
		<MEASURELINK>../../../documents/2022/pdf/HB/1000-1099/HB1007IN.pdf</MEASURELINK>
		<SHORTTITLE>Mississippi Medical Cannabis Compassion Act; create.</SHORTTITLE>
		<AUTHOR>Ford (73rd)</AUTHOR>
		<AUTHORLINK>../House_authors/Ford_(73rd).xml</AUTHORLINK>
		<ACTION>02/01 (H) Died In Committee</ACTION>
		<ACTIONLINK>../history/HB/HB1007.xml</ACTIONLINK>
		<FLAGS> %  </FLAGS>
	</MSRGROUP>
	<MSRGROUP>
		<MEASURE>SB2095</MEASURE>
		<MEASURELINK>../../../documents/2022/pdf/SB/2001-2099/SB2095SG.pdf</MEASURELINK>
		<SHORTTITLE>Mississippi Medical Cannabis Act; create.</SHORTTITLE>
		<AUTHOR>Blackwell</AUTHOR>
		<AUTHORLINK>../Senate_authors/Blackwell.xml</AUTHORLINK>
		<ACTION>02/02 Approved by Governor</ACTION>
		<ACTIONLINK>../history/SB/SB2095.xml</ACTIONLINK>
		<FLAGS>*%  </FLAGS>
	</MSRGROUP>
</LASTACTION>
"""
HISTORY = """<HISTORY>
	<YEAR>2022</YEAR>
	<SHORTTITLE>Mississippi Medical Cannabis Act; create.</SHORTTITLE>
	<ACTION>
		<ACT_NUMBER> 3</ACT_NUMBER>
		<ACT_DESC>01/13 (S) Amended</ACT_DESC>
	</ACTION>
	<ACTION>
		<ACT_NUMBER> 4</ACT_NUMBER>
		<ACT_DESC>01/13 (S) Passed As Amended</ACT_DESC>
		<ACT_VOTE>../../../../2022/pdf/votes/senate/0100012.pdf</ACT_VOTE>
	</ACTION>
	<ACTION>
		<ACT_NUMBER>10</ACT_NUMBER>
		<ACT_DESC>01/19 (H) Title Suff Do Pass As Amended</ACT_DESC>
	</ACTION>
	<ACTION>
		<ACT_NUMBER>11</ACT_NUMBER>
		<ACT_DESC>01/19 (H) Amended</ACT_DESC>
	</ACTION>
	<ACTION>
		<ACT_NUMBER>12</ACT_NUMBER>
		<ACT_DESC>01/19 (H) Passed As Amended</ACT_DESC>
		<ACT_VOTE>../../../../2022/pdf/votes/house/0160003.pdf</ACT_VOTE>
	</ACTION>
	<ACTION>
		<ACT_NUMBER>20</ACT_NUMBER>
		<ACT_DESC>01/26 (S) Conference Report Adopted</ACT_DESC>
		<ACT_VOTE>../../../../2022/pdf/votes/senate/0230003.pdf</ACT_VOTE>
	</ACTION>
	<ACTION>
		<ACT_NUMBER>22</ACT_NUMBER>
		<ACT_DESC>01/26 (H) Conference Report Adopted</ACT_DESC>
		<ACT_VOTE>../../../../2022/pdf/votes/house/0230007.pdf</ACT_VOTE>
	</ACTION>
	<DOCUMENTS>
		<AMENDMENTS>
			<HAM>
				<HAM_DESC>Amendment No 3</HAM_DESC>
				<HAM_DISP>Lost</HAM_DISP>
				<HAM_PDF>../../../../documents/2022/pdf/ham/SB2095_H_Amend_03.htm</HAM_PDF>
				<HAM_OTHER>../../../../../documents/2022/html/ham/SB2095_H_Amend_03.htm</HAM_OTHER>
				<HAM_VDESC>Voice Vote</HAM_VDESC>
			</HAM>
			<HAM>
				<HAM_DESC>Amendment No 4</HAM_DESC>
				<HAM_DISP>Lost</HAM_DISP>
				<HAM_PDF>../../../../documents/2022/pdf/ham/SB2095_H_Amend_04.htm</HAM_PDF>
				<HAM_OTHER>../../../../../documents/2022/html/ham/SB2095_H_Amend_04.htm</HAM_OTHER>
				<HAM_VOTE>../../../../2022/pdf/votes/house/0160002.pdf</HAM_VOTE>
				<HAM_VDESC>{Vote}</HAM_VDESC>
			</HAM>
			<SAM>
				<SAM_DESC>Amendment No 1</SAM_DESC>
				<SAM_DISP>Lost</SAM_DISP>
				<SAM_PDF>../../../../documents/2022/pdf/sam/SB2095_S_Amend_01.pdf</SAM_PDF>
				<SAM_OTHER>../../../../../documents/2022/html/sam/SB2095_S_Amend_01.htm</SAM_OTHER>
				<SAM_VOTE>../../../../2022/pdf/votes/senate/0100007.pdf</SAM_VOTE>
				<SAM_VDESC>{Vote}</SAM_VDESC>
			</SAM>
			<SAM>
				<SAM_DESC>Amendment No 2</SAM_DESC>
				<SAM_DISP>Not Germane</SAM_DISP>
				<SAM_PDF>../../../../documents/2022/pdf/sam/SB2095_S_Amend_02.pdf</SAM_PDF>
				<SAM_OTHER>../../../../../documents/2022/html/sam/SB2095_S_Amend_02.htm</SAM_OTHER>
			</SAM>
		</AMENDMENTS>
	</DOCUMENTS>
</HISTORY>
"""
AMENDMENT_VOTE = """Mississippi House of Representatives
2022 Regular Session
Amendment No 4 to S. B. No. 2095 lost by the following vote:
Yeas--Arnold, Beckett, Bomgar, Bounds, Boyd, Brown (20th), Busby, Calvert, 
Crawford, Criswell, Currie, Darnell, Eubanks, Ford (73rd), Haney, Hobgood-Wilkes, 
Hopkins, Horne, Huddleston, Kinkade, Ladner, Lancaster, Mangold, McCarty, McKnight, 
McLean, McLeod, Miles, Owen, Pigott, Rushing, Sanford, Scoggin, Scott, Smith, Tullos, 
Turner, Watson, Weathersby, Williamson, Wright. Total--41.
Nays--Aguirre, Anderson (110th), Anderson (122nd), Anthony, Bailey, Bain, 
Banks, Barnett, Barton, Bell (21st), Bell (65th), Bennett, Blackmon, Burnett, Carpenter, 
Clark, Clarke, Creekmore IV, Crudup, Denton, Deweese, Eure, Evans (45th), Faulkner, 
Felsher, Ford (54th), Foster, Gibbs (36th), Goodin, Guice, Hale, Harness, Hines, Horan, 
Johnson, Karriem, Massengill, McCray, McGee, Mickens, Mims, Newman, Osborne, 
Paden, Patterson, Porter, Powell, Read, Reynolds, Roberson, Rosebud, Sanders, 
Shanks, Stamps, Steverson, Straughter, Taylor, Thompson, Tubb, Walker, Wallace, 
White, Williams-Barnes, Yancey, Yates, Young, Zuber, Mr. Speaker. Total--68.
Absent or those not voting--Brown (70th), Byrd, Cockerham, Hood, Jackson, 
Lamar, Morgan, Oliver, Robinson, Summers. Total--10.
Present--Evans (91st), Gibbs (72nd), Holloway. Total--3.
DISCLAIMER
All information provided on the Mississippi Legislative Website is believed to be correct.
"""
PASSAGE_VOTE = """Mississippi Senate
2022 Regular Session
S. B. No. 2095 passed by the following vote:
Yeas--Alpha, Bravo (12th), Bravo (13th),
Charlie-
Delta, Mr. President. Total--5.
Nays--Echo. Total--1.
Absent or those not voting--None. Total--0.
Necessary for Passage--31.
DISCLAIMER
"""


class MississippiVotes(unittest.TestCase):
    def test_list_and_history(self):
        session, items = ms.measures(ALL, LIST_URL)
        self.assertEqual(session, '2022 Regular Session')
        hits = [m for m in items if ms.CANNABIS.search(m[1])]
        self.assertEqual([m[0] for m in hits], ['HB 1007', 'SB 2095'])
        self.assertEqual(hits[1][2], HIST_URL)
        votes, _ = ms.history_votes(HISTORY, HIST_URL, 2022)
        floor = [v for v in votes if v[4]]
        self.assertEqual([(v[0], v[2], v[3]) for v in floor],
                         [('S', 'Passed As Amended', '2022-01-13'), ('H', 'Passed As Amended', '2022-01-19'),
                          ('S', 'Conference Report Adopted', '2022-01-26'), ('H', 'Conference Report Adopted', '2022-01-26')])
        self.assertEqual(floor[1][1], 'https://billstatus.ls.state.ms.us/2022/pdf/votes/house/0160003.pdf')
        amend = [v for v in votes if not v[4]]
        self.assertIn(('H', 'https://billstatus.ls.state.ms.us/2022/pdf/votes/house/0160002.pdf', 'House Amendment No 4 (Lost)', '', False), amend)

    def test_vote_text(self):
        rc, problem = ms.parse_vote(AMENDMENT_VOTE)
        self.assertIsNone(problem)
        self.assertEqual(rc['tally'], {'yea': 41, 'nay': 68, 'absent_or_not_voting': 10, 'present': 3})
        self.assertEqual(rc['result'], 'Lost')
        votes = dict(rc['votes'])
        self.assertEqual((votes['Brown (20th)'], votes['Mr. Speaker'], votes['Byrd'], votes['Holloway']), ('Yea', 'Nay', 'Not voting', 'Present'))
        rc, problem = ms.parse_vote(PASSAGE_VOTE)
        self.assertIsNone(problem)
        self.assertEqual([n for n, _ in rc['votes']], ['Alpha', 'Bravo (12th)', 'Bravo (13th)', 'Charlie-Delta', 'Mr. President', 'Echo'])
        self.assertIn('printed 42', ms.parse_vote(AMENDMENT_VOTE.replace('Total--41', 'Total--42'))[1])
        self.assertIsNone(ms.parse_vote(PASSAGE_VOTE.replace('Nays--Echo. Total--1.', 'Nays--Echo. Total--1. Paired--Fox. Total--1.'))[0])

    def record(self):
        rolls, people = [], {}
        for text, url, motion, day, passage, ch in (
                (PASSAGE_VOTE, 'https://billstatus.ls.state.ms.us/2022/pdf/votes/senate/0100012.pdf', 'Passed As Amended', '2022-01-13', True, 'S'),
                (AMENDMENT_VOTE, 'https://billstatus.ls.state.ms.us/2022/pdf/votes/house/0160002.pdf', 'House Amendment No 4 (Lost)', '', False, 'H')):
            rc, _ = ms.parse_vote(text)
            votes = []
            for name, vote in rc['votes']:
                key, p = ms.person(ch, name, '2022 Regular Session')
                people.setdefault(key, p)
                votes.append((key, vote))
            rolls.append({'session_name': '2022 Regular Session', 'year_start': 2022, 'year_end': 2022, 'bill': 'SB 2095',
                          'title': 'Mississippi Medical Cannabis Act; create.', 'bill_link': HIST_URL, 'date': day, 'chamber': ch,
                          'committee': None, 'motion': motion, 'source': url, 'votes': votes, 'tally': rc['tally'],
                          'passage': passage, 'result': rc['result']})
        return build_record('MS', rolls, people, {'name': 'x', 'url': 'y', 'note': 'z'}, {'vote_codes': 'v', 'passage': 'p'})

    def test_record(self):
        rec = self.record()
        self.assertEqual(len(rec['roll_calls']), 2)
        self.assertEqual(sum(r['is_passage'] for r in rec['roll_calls']), 1)
        self.assertTrue(all(v['vote_text'] in VOTE_TEXTS for r in rec['roll_calls'] for v in r['votes']))
        a = next(r for r in rec['roll_calls'] if r['chamber'] == 'H')
        self.assertEqual((a['yea'], a['nay'], a['nv']), (41, 68, 13))
        p = rec['people']['MS-H-anderson-110th']
        self.assertEqual((p['last_name'], p['district'], p['party']), ('Anderson', '110', None))
        self.assertIsNone(rec['people']['MS-H-byrd']['district'])
        self.assertIn('MS-S-presiding-officer-2022-regular-session', rec['people'])

    def test_page(self):
        html = vote_pages.state_body('MS', 'Mississippi', self.record())
        self.assertIn('Mississippi Medical Cannabis Act', html)
        self.assertIn('billstatus.ls.state.ms.us', html)


class RealVoteFiles(unittest.TestCase):
    """pdftotext output of two real 2025 vote files (vacancies, '----None.' and 'Voting Present' sections)."""
    def test_house_and_senate(self):
        from pathlib import Path
        from pipeline import ms_votes
        d = Path(__file__).parent / 'fixtures/votes'
        r, p = ms_votes.parse_vote((d / 'ms_house_2025_0220010.txt').read_text())
        self.assertIsNone(p)
        self.assertEqual(r['tally'], {'yea': 113, 'nay': 5, 'absent_or_not_voting': 2})
        self.assertEqual(r['vacancies'], 2)
        r, p = ms_votes.parse_vote((d / 'ms_senate_2025_0640017.txt').read_text())
        self.assertIsNone(p)
        self.assertEqual(r['tally'], {'yea': 40, 'nay': 10, 'absent_or_not_voting': 0, 'present': 1})
        self.assertIn(('Ladner', 'Present'), r['votes'])


if __name__ == '__main__':
    unittest.main()
