"""Colorado votes from the General Assembly's own pages (pipeline/co_votes.py), on trimmed real snippets (floor vote
page, bill page) and made-up rows in the described layout (bill search, committee vote, legislator list), with no network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.co_votes as co  # noqa: E402
import pipeline.votes_common as vc  # noqa: E402
import vote_pages  # noqa: E402

FLOOR = '<div class=\'bill-votes\'>\n  <div class=\'page-heading header-block\'>\n  <h1>Floor Vote</h1>\n  <div class=\'tag-heading-white\'>\n    SB24-076\n  </div>\n  <h2>Streamline Marijuana Regulation</h2>\n  <h3><span class="icon"><i class="fa-solid fa-landmark-dome" aria-hidden="true"></i></span> Senate</h3>\n</div>\n  <div class="site-max-width">\n      <div class="standard-table dyn-tbl mobile-cell-stripe subpage-top-margin">\n  <div class="row pb-0">\n    <div class="col-12 p-0">\n      <h3 class="text-center">Summary</h3>\n      <table role="table" class="table">\n        <thead>\n          <tr role="row">\n            <th role="columnheader">Calendar</th>\n            <th role="columnheader">Motion</th>\n            <th role="columnheader" class="text-right">Voted on</th>\n          </tr>\n        </thead>\n        <tbody>\n          <tr role="row">\n            <td data-label="Calendar">\n              <span>House amendments</span>\n            </td>\n            <td data-label="Motion">\n              <span>Concur</span>\n            </td>\n            <td class="text-right" data-label="Voted on">\n              <span>05/08/2024 10:39:06 AM</span>\n            </td>\n          </tr>\n        </tbody>\n      </table>\n    </div>\n  </div>\n</div>\n<div class="standard-table">\n  <div class="row pb-0">\n<div class="col-12 col-md-6 p-0 pr-md-2">\n  <h3 class="text-center">Vote Count</h3>\n  <table class="table no-stripes">\n    <tbody>\n        <tr>\n          <td class="large-text">\n            <div class="count-tag Yes">\n              34\n            </div>\n            <span id="tooltip-yes-4c99a5ba">Yes</span>\n          </td>\n        </tr>\n        <tr>\n          <td class="large-text">\n            <div class="count-tag No">\n              0\n            </div>\n            <span id="tooltip-no-392e3f65">No</span>\n          </td>\n        </tr>\n        <tr>\n          <td class="large-text">\n            <div class="count-tag Absent">\n              0\n            </div>\n            <span id="tooltip-absent-89df24cc">Absent</span>\n          </td>\n        </tr>\n        <tr>\n          <td class="large-text">\n            <div class="count-tag Excused">\n              1\n            </div>\n            <span id="tooltip-excused-ea928759">Excused</span>\n          </td>\n        </tr>\n        <tr>\n          <td class="large-text">\n            <div class="count-tag oneseven-c">\n              0\n            </div>\n            <span id="tooltip-17c-9a91d0bc">17C</span>\n          </td>\n        </tr>\n        <tr>\n          <td class="large-text">\n            <div class="count-tag oneseven-d">\n              0\n            </div>\n            <span id="tooltip-17d-8d198b2a">17D</span>\n          </td>\n        </tr>\n    </tbody>\n  </table>\n</div>\n    <div class="col-12 col-md-6 p-0 pl-md-2">\n  <h3 class="text-center">Votes by Senate member</h3>\n  <table class="table mb-site">\n    <tbody>\n        <tr role="row">\n          <td>Baisley</td>\n          <td class="text-right">\n          <span class="icon vote-icon Yes">\n            <i class="fa-solid fa-thumbs-up" aria-hidden="true"></i>\n          </span>\n          <span class="vote-tag Yes">\n            Yes\n          </span>\n          </td>\n        </tr>\n        <tr role="row">\n          <td>Pelton B.</td>\n          <td class="text-right">\n          <span class="vote-tag No">\n            No\n          </span>\n          </td>\n        </tr>\n        <tr role="row">\n          <td>Winter F.</td>\n          <td class="text-right">\n          <span class="vote-tag Excused">\n            Excused\n          </span>\n          </td>\n        </tr>\n        <tr role="row">\n          <td>President</td>\n          <td class="text-right">\n          <span class="icon vote-icon Yes">\n            <i class="fa-solid fa-thumbs-up" aria-hidden="true"></i>\n          </span>\n          <span class="vote-tag Yes">\n            Yes\n          </span>\n          </td>\n        </tr>\n    </tbody>\n  </table>'

BILL_PAGE = '''<h4 class="mb-2 mb-md-0">Senate Votes (1)</h4>
<table class="table mb-0" role='table'><tbody>
        <tr class='mb-0' role="row">
            <td class="" data-label="Date"><span>05/08/2024</span></td>
            <td class="" data-label="Calendar"><span>House Amendments</span></td>
            <td class="" data-label="Motion"><span>CONCUR</span></td>
            <td class="text-right" data-label="Vote Document">
              <span><a class="link-primary" aria-label="View vote record" href="https://leg.colorado.gov/bill_votes/11872"> Vote record</a></span>
            </td>
        </tr></tbody></table>
    <button class="d-flex gen-accordion-toggle w-100 collapsed" aria-label="04/25/2024 | Senate Appropriations (2)" type="button">
      <h4 class="mb-2 mb-md-0">04/25/2024 | Senate Appropriations (2)</h4></button>
  <table class="table mb-0" role='table'><tbody>
        <tr class='mb-0' role="row">
            <td class="" data-label="Activity"><span>Adopt amendment L.008</span></td>
            <td class="" data-label="Vote"><span>The motion passed without objection.</span></td>
            <td class="text-right" data-label="Documents"><span><a class="link-primary" aria-label="View vote Summary" href="/committee_meeting_hearing_items/4646/votes/5478"> Vote summary</a></span></td>
        </tr>
        <tr class='mb-0' role="row">
            <td class="" data-label="Activity"><span>Refer Senate Bill 24-076, as amended, to the Committee of the Whole.</span></td>
            <td class="" data-label="Vote"><span>The motion passed on a vote of 8-1.</span></td>
            <td class="text-right" data-label="Documents"><span><a class="link-primary" aria-label="View vote Summary" href="/committee_meeting_hearing_items/4646/votes/5507"> Vote summary</a></span></td>
        </tr></tbody></table>'''

SEARCH = '''<p>Showing 1 - 25 of 8137 bills, memorials, &amp; resolutions</p>
<div class="result"><h4>SB24-076</h4><span>Bill</span><span>2024 Regular Session</span>
<a href="https://leg.colorado.gov/bills/SB24-076">Streamline Marijuana Regulation</a>
<p>LONG TITLE: Concerning the regulation of marijuana.</p><p>LAST ACTION: 06/06/2024 | Governor Signed</p>
<p>SUBJECTS: Liquor, Tobacco, &amp; Marijuana</p><p>SPONSORS: <a href="https://leg.colorado.gov/legislators/kyle-mullica">Sen. K. Mullica</a></p></div>
<div class="result"><h4>HB24-1038</h4><span>Bill</span><span>2024 Regular Session</span>
<a href="https://leg.colorado.gov/bills/HB24-1038">County Commissioner Redistricting</a>
<p>LONG TITLE: Concerning county commissioner redistricting.</p></div>'''

COMMITTEE = '''<h1>Vote Summary</h1><h2>Streamline Marijuana Regulation</h2><h3>Senate Appropriations</h3>
<h3 class="text-center">Votes by Committee Member</h3><table class="table"><tbody>
<tr role="row"><td>James Coleman</td><td class="text-right"><span class="vote-tag Yes">Yes</span></td></tr>
<tr role="row"><td>Bob Gardner</td><td class="text-right"><span class="vote-tag No">No</span></td></tr>
</tbody></table>'''

ROSTER = [{'slug': 'james-coleman', 'name': 'James Coleman', 'last_name': 'Coleman', 'first_name': 'James', 'chamber': 'S',
           'district': '33', 'party_name': 'Democrat'},
          {'slug': 'barbara-kirkmeyer', 'name': 'Barbara Kirkmeyer', 'last_name': 'Kirkmeyer', 'first_name': 'Barbara',
           'chamber': 'S', 'district': '23', 'party_name': 'Republican'},
          {'slug': 'bob-pelton', 'name': 'Bob Pelton', 'last_name': 'Pelton', 'first_name': 'Bob', 'chamber': 'S',
           'district': '1', 'party_name': 'Republican'},
          {'slug': 'rod-pelton', 'name': 'Rod Pelton', 'last_name': 'Pelton', 'first_name': 'Rod', 'chamber': 'S',
           'district': '35', 'party_name': 'Republican'}]

ROSTER_PAGE = '''<form action="/legislators" method="get"><select name="session_id"><option value="">All</option>
<option value="91" selected>2026 Regular Session</option><option value="88">2024 Regular Session</option></select></form>
<table><tbody><tr><td>Senator</td><td><a href="https://leg.colorado.gov/legislators/judy-amabile">Amabile, Judy</a></td>
<td>18</td><td>Democrat</td><td>303-866-4872</td></tr></tbody></table>'''


class ColoradoVotes(unittest.TestCase):
    def test_search_page(self):
        rows, total = co.parse_search_page(SEARCH)
        self.assertEqual(total, 8137)
        self.assertEqual([r['bill'] for r in rows], ['SB24-076', 'HB24-1038'])
        self.assertEqual((rows[0]['session'], rows[0]['year']), ('2024 Regular Session', 2024))
        self.assertEqual(rows[0]['long_title'], 'Concerning the regulation of marijuana.')
        self.assertTrue(vc.CANNABIS.search(rows[0]['title']))
        self.assertFalse(vc.CANNABIS.search(rows[1]['title'] + ' ' + rows[1]['long_title']))

    def test_bill_page(self):
        floor, comm = co.parse_bill_page(BILL_PAGE, 'https://leg.colorado.gov/bills/sb24-076')
        self.assertEqual(floor, ['https://leg.colorado.gov/bill_votes/11872'])
        self.assertEqual([c['url'] for c in comm], ['https://leg.colorado.gov/committee_meeting_hearing_items/4646/votes/5478',
                                                    'https://leg.colorado.gov/committee_meeting_hearing_items/4646/votes/5507'])
        self.assertEqual((comm[1]['date'], comm[1]['committee']), ('2024-04-25', 'Senate Appropriations'))

    def test_floor_and_committee_pages(self):
        v = co.parse_floor_page(FLOOR)
        self.assertEqual((v['bill'], v['title'], v['chamber']), ('SB24-076', 'Streamline Marijuana Regulation', 'S'))
        self.assertEqual((v['calendar'], v['motion'], v['date']), ('House amendments', 'Concur', '2024-05-08'))
        self.assertEqual(v['votes'], [('Baisley', 'Yea'), ('Pelton B.', 'Nay'), ('Winter F.', 'Excused'), ('President', 'Yea')])
        self.assertEqual(v['tally']['yes'], 34)
        self.assertTrue(co.floor_passage(v['calendar'], v['motion']))
        self.assertTrue(co.floor_passage('Third Reading', 'BILL'))
        self.assertFalse(co.floor_passage('Third Reading', 'Amendment'))
        self.assertEqual(co.member_rows(COMMITTEE), [('James Coleman', 'Yea'), ('Bob Gardner', 'Nay')])

    def test_roster(self):
        rows = co.parse_roster(ROSTER_PAGE)
        self.assertEqual(rows[0]['slug'], 'judy-amabile')
        self.assertEqual((rows[0]['name'], rows[0]['chamber'], rows[0]['district'], rows[0]['party_name']),
                         ('Judy Amabile', 'S', '18', 'Democrat'))
        opts = co.session_options(ROSTER_PAGE)
        self.assertEqual(opts['2024 Regular Session'], 'https://leg.colorado.gov/legislators?session_id=88')
        self.assertEqual(co.match('Pelton B.', 'S', ROSTER)['slug'], 'bob-pelton')
        self.assertIsNone(co.match('Pelton', 'S', ROSTER))
        self.assertEqual(co.match('James Coleman', 'S', ROSTER)['slug'], 'james-coleman')

    def record(self):
        run = co.Run(0, 1)
        run.rosters['2024 Regular Session'] = ROSTER
        run.roster_urls = {}
        b = {'bill': 'SB24-076', 'title': 'Streamline Marijuana Regulation', 'session': '2024 Regular Session', 'year': 2024,
             'url': 'https://leg.colorado.gov/bills/SB24-076'}
        v = co.parse_floor_page(FLOOR)
        run.add(b, 'S', v['date'], None, 'House amendments - Concur', 'https://leg.colorado.gov/bill_votes/11872', v['votes'],
                True, v['tally'], '11872')
        run.add(b, 'S', '2024-04-25', 'Senate Appropriations', 'Refer Senate Bill 24-076',
                'https://leg.colorado.gov/committee_meeting_hearing_items/4646/votes/5507', co.member_rows(COMMITTEE), False, None, '5507')
        return vc.build_record('CO', run.rolls, run.people, co.SOURCE, co.RULES)

    def test_record(self):
        rec = self.record()
        floor = next(r for r in rec['roll_calls'] if r['desc'].startswith('Floor'))
        comm = next(r for r in rec['roll_calls'] if r['desc'].startswith('Committee'))
        self.assertTrue(floor['is_passage'])
        self.assertFalse(comm['is_passage'])
        self.assertEqual((floor['yea'], floor['nay'], floor['excused']), (2, 1, 1))
        self.assertEqual(rec['people']['CO-bob-pelton']['party'], 'R')
        self.assertEqual(rec['people']['CO-james-coleman']['district'], 'SD-33')
        self.assertIn('CO-S-president-2024', rec['people'])
        self.assertIn('CO-S-baisley', rec['people'])  # no roster match: printed name, no party
        self.assertIsNone(rec['people']['CO-S-baisley']['party'])
        self.assertEqual(rec['people']['CO-S-winter-f']['last_name'], 'Winter')

    def test_page(self):
        html = vote_pages.state_body('CO', 'Colorado', self.record())
        self.assertIn('Streamline Marijuana Regulation', html)
        self.assertIn('leg.colorado.gov', html)


if __name__ == '__main__':
    unittest.main()
