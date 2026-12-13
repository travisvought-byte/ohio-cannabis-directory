"""Nebraska votes from the Legislature's own pages (pipeline/ne_votes.py), on trimmed real snippets, with no network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ne_votes as ne  # noqa: E402
import pipeline.votes_common as vc  # noqa: E402
import vote_pages  # noqa: E402

DAY_PAGE = '''<h2>Introduced Legislation for January 18th, 2023</h2>
<h3>108th Legislature, 1st Regular Session - Day 10</h3>
<table class="table"><thead><tr><th>Document</th><th>Introducer</th><th>Description</th></tr></thead><tbody>
<tr><td><a href="/bills/view_bill.php?DocumentID=50428">LB628</a></td>
<td><a href="/bills/search_by_introducer.php?Introducer=186">Jacobson</a></td>
<td>Change provisions relating to limited liability companies and professional corporations</td></tr>
<tr><td><a href="/bills/view_bill.php?DocumentID=43730">LB474</a></td>
<td><a href="/bills/search_by_introducer.php?Introducer=101">Wishart</a></td>
<td>Adopt the Medicinal Cannabis Act</td></tr>
</tbody></table>'''

BILL_PAGE = '''<h2>LB474 - Adopt the Medicinal Cannabis Act</h2>
<table class="table history table-condensed table-striped table-borderless"><tbody>
<tr>
    <td class="py-1">May 12, 2021</td>
    <td class="py-1">Slama MO65 Bracket until June 10, 2021 adopted</td>
    <td class="py-1 text-end pe-4"><a href='/FloorDocs/107/PDF/Journal/r1journal.pdf#page=1500'>1500</a></td>
    <td class="py-1"><a href="/bills/view_votes.php?KeyID=7036">16-27-6</a></td>
</tr>
<tr>
    <td class="py-1">Jan 07, 2021</td>
    <td class="py-1">Date of introduction</td>
    <td class="py-1 text-end pe-4"><a href='/FloorDocs/107/PDF/Journal/r1journal.pdf#page=88'>88</a></td>
    <td class="py-1"></td>
</tr>
</tbody></table>'''

VOTE_PAGE = '''<div class="card-header leg-header">
		        LB474 - Adopt the Medicinal Cannabis Act
		    </div>
		    <table class="table table-sm mb-0">
				<tr><td><span class="row">
							<span class="col-lg-3 col-sm-2">
								<b>Stage:</b>
							</span>
							<span class="col-lg-4 col-sm-4">
								General File
							</span>
							<span class="col-lg-2 col-sm-2">
								<b>Date of Vote:</b>
							</span>
							<span class="col-lg-3 col-sm-4">
								May 12, 2021
							</span>
				</span></td></tr>
				<tr><td><span class="row">
							<span class="col-lg-3 col-sm-6">
								<b>Motion/Amendment:</b>
							</span>
							<span class="col-lg-9 col-sm-6">
								AM 824 Judiciary - MO 65 Slama - BRACKET UNTIL 06/10/21
							</span>
				</span></td></tr>
		        <tr><td><span class="row">
		            		<span class="col-lg-1 col-sm-2"><b>Totals:</b></span>
		            		<span class="col-lg-1 col-sm-2"><b>Yes:</b> 2</span>
		            		<span class="col-lg-1 col-sm-2"><b>No:</b> 2</span>
		            		<span class="col-lg-3 col-sm-2"><b>Present Not Voting:</b> 1</span>
		            		<span class="col-lg-3 col-sm-2"><b>Absent Not Voting:</b> 0</span>
		            		<span class="col-lg-3 col-sm-2"><b>Excused Not Voting:</b> 1</span>
				</span></td></tr>
		    </table>
<div id="by_vote_viewport">
		<div class="card mb-4">
			<div class="card-header leg-header">
				Yes : 2
			</div>
			<table class="table table-sm mb-0"><tr><td class="row py-0 mx-0">
						<div class="col py-1">
							Albrecht
						</div>
						<div class="col py-1 border-start">
							Hansen, B.
						</div>
			</td></tr></table>
		</div>
		<div class="card mb-4">
			<div class="card-header leg-header">
				No : 2
			</div>
			<table class="table table-sm mb-0"><tr><td class="row py-0 mx-0">
						<div class="col py-1">
							Pansing Brooks
						</div>
						<div class="col py-1 border-start">
							Cavanaugh, J.
						</div>
						<div class="col py-1 border-start">
						</div>
			</td></tr></table>
		</div>
		<div class="card mb-4">
			<div class="card-header leg-header">
				Present Not Voting: 1
			</div>
			<table class="table table-sm mb-0"><tr><td class="row py-0 mx-0">
						<div class="col py-1">
							Gragert
						</div>
			</td></tr></table>
		</div>
		<div class="card mb-4">
			<div class="card-header leg-header">
				Excused Not Voting: 1
			</div>
			<table class="table table-sm mb-0"><tr><td class="row py-0 mx-0">
						<div class="col py-1">
							Groene
						</div>
			</td></tr></table>
		</div>
</div>
<div id="alpha_viewport" style="display:none;">
			<div class="card-header leg-header">
				Individual Votes
			</div>
			<div class="col py-1"> Albrecht </div><div class="col py-1 text-end"> Yes </div>
</div>'''


class NebraskaVotes(unittest.TestCase):
    def test_day_page(self):
        heading, day, rows = ne.parse_day_page(DAY_PAGE, 'https://nebraskalegislature.gov/calendar/legislation.php?day=2023-01-18')
        self.assertEqual(day, 10)
        self.assertEqual(ne.session_of(heading, 2023), ('108th Legislature (2023-2024)', 2023, 2024))
        self.assertEqual([r['bill'] for r in rows], ['LB628', 'LB474'])
        hits = [r for r in rows if vc.CANNABIS.search(r['title'])]
        self.assertEqual(hits[0]['url'], 'https://nebraskalegislature.gov/bills/view_bill.php?DocumentID=43730')
        self.assertEqual(ne.session_of('108th Legislature, 1st Special Session - Day 2', 2024)[0],
                         '108th Legislature, 1st Special Session (2024)')

    def test_bill_and_vote_pages(self):
        bill, title, links = ne.parse_bill_page(BILL_PAGE, 'https://nebraskalegislature.gov/bills/view_bill.php?DocumentID=43730')
        self.assertEqual((bill, title), ('LB474', 'Adopt the Medicinal Cannabis Act'))
        self.assertEqual([x['url'] for x in links], ['https://nebraskalegislature.gov/bills/view_votes.php?KeyID=7036'])
        v = ne.parse_vote_page(VOTE_PAGE)
        self.assertEqual((v['stage'], v['date']), ('General File', '2021-05-12'))
        self.assertEqual(v['votes'], [('Albrecht', 'Yea'), ('Hansen, B.', 'Yea'), ('Pansing Brooks', 'Nay'), ('Cavanaugh, J.', 'Nay'),
                                      ('Gragert', 'Present'), ('Groene', 'Excused')])
        self.assertEqual(v['tally']['excused not voting'], 1)
        self.assertFalse(ne.is_passage(v['stage'], v['motion']))
        self.assertTrue(ne.is_passage('Final Reading', ''))
        self.assertTrue(ne.is_passage('Final Reading', 'Motion to override veto'))

    def record(self):
        v = ne.parse_vote_page(VOTE_PAGE)
        people = {ne.person_key(n): {'name': n, 'last_name': n.split(',')[0], 'party': None, 'district': None, 'role': 'Sen'}
                  for n, _ in v['votes']}
        rolls = [{'session_name': '107th Legislature (2021-2022)', 'year_start': 2021, 'year_end': 2022, 'bill': 'LB474',
                  'title': v['title'], 'bill_link': 'https://nebraskalegislature.gov/bills/view_bill.php?DocumentID=43730',
                  'date': v['date'], 'chamber': 'L', 'committee': None, 'motion': f"{v['stage']} - {v['motion']}",
                  'source': 'https://nebraskalegislature.gov/bills/view_votes.php?KeyID=7036',
                  'votes': [(ne.person_key(n), x) for n, x in v['votes']], 'passage': False, 'tally': v['tally']}]
        return vc.build_record('NE', rolls, people, {'name': 'Nebraska Legislature', 'url': ne.BASE + '/', 'note': 'test'},
                               {'vote_codes': 'test', 'passage': 'test'})

    def test_record(self):
        rec = self.record()
        rc = rec['roll_calls'][0]
        self.assertEqual((rc['yea'], rc['nay'], rc['nv'], rc['excused']), (2, 2, 2, 1))
        self.assertFalse(rc['is_passage'])
        self.assertEqual(rc['location'], 'Legislature floor')
        self.assertIn('NE-L-cavanaugh-j', rec['people'])
        self.assertIsNone(rec['people']['NE-L-cavanaugh-j']['party'])

    def test_page(self):
        html = vote_pages.state_body('NE', 'Nebraska', self.record())
        self.assertIn('Medicinal Cannabis Act', html)
        self.assertIn('nebraskalegislature.gov', html)


if __name__ == '__main__':
    unittest.main()
