"""New Hampshire votes from the General Court's bill-status pages (pipeline/nh_votes.py). The roll-call page snippet is
trimmed from a real page (HB2, 2021, Senate vote 439); the House rows, the roll-call list and the search results are
made up in the same layout."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.nh_votes as nh  # noqa: E402
import vote_pages  # noqa: E402

SENATE_PAGE = '''<dl class="rollcall-facts">
  <div><dt>Vote Date</dt><dd>06/24/2021</dd></div>
  <div><dt>Vote #</dt><dd>439</dd></div>
  <div class="fact-wide"><dt>Question / Motion</dt><dd>Conference Committee Report</dd></div>
  <div><dt>Yeas</dt><dd><a href="rc_yeahnay.aspx?yn=1&amp;vs=439&amp;sy=2021&amp;lb=S">2<span class="visually-hidden"> — list the members voting yea</span></a></dd></div>
  <div><dt>Nays</dt><dd><a href="rc_yeahnay.aspx?yn=2&amp;vs=439&amp;sy=2021&amp;lb=S">1<span class="visually-hidden"> — list the members voting nay</span></a></dd></div>
</dl>
<table class="votes-table"><caption>3 members &mdash; Senate vote 439, 06/24/2021</caption>
<thead><tr><th scope="col">Senate Member</th><th scope="col">Party</th><th scope="col">County</th><th scope="col">District</th><th scope="col">Vote</th></tr></thead>
<tbody>
  <tr><th scope="row" class="member-name">
     <a href="http://www.gencourt.state.nh.us/senate/members/webpages/district12.aspx">Avard, Kevin</a></th>
     <td>Republican</td><td>Hillsborough</td><td>12</td><td>Yea</td></tr>
  <tr><th scope="row" class="member-name">
Cavanaugh, Kevin                                        </th>
     <td>Democrat</td><td></td><td>16</td><td>Nay</td></tr>
  <tr><th scope="row" class="member-name">
     <a href="http://www.gencourt.state.nh.us/senate/members/webpages/district21.aspx">Perkins Kwoka, Rebecca</a></th>
     <td>Democrat</td><td>Rockingham</td><td>21</td><td>Yea</td></tr>
</tbody></table>'''

HOUSE_PAGE = '''<dl><div><dt>Vote Date</dt><dd>02/16/2022</dd></div><div><dt>Vote #</dt><dd>34</dd></div>
<div><dt>Question / Motion</dt><dd>Table</dd></div><div><dt>Yeas</dt><dd>1</dd></div><div><dt>Nays</dt><dd>1</dd></div>
<div><dt>Not Voting</dt><dd>1</dd></div><div><dt>Absent</dt><dd>1</dd></div></dl>
<table class="votes-table"><tbody>
<tr><th scope="row" class="member-name">Abbas, Daryl</th><td>Republican</td><td>Rockingham</td><td>08</td><td>Yea</td></tr>
<tr><th scope="row" class="member-name"><a href="http://www.gencourt.state.nh.us/house/members/member.aspx?member=377203">Aldrich, Glen</a></th><td>Republican</td><td>Belknap</td><td>02</td><td>Nay</td></tr>
<tr><th scope="row" class="member-name">Abel, Richard</th><td>Democrat</td><td>Grafton</td><td>13</td><td>Excused</td></tr>
<tr><th scope="row" class="member-name">Abbott, Michael</th><td>Democrat</td><td>Cheshire</td><td>06</td><td>Not Voting</td></tr>
</tbody></table>'''

LIST_PAGE = '''<table><tr><th>Details</th><th>Vote Date</th></tr>
<tr><td><a href="billstatus_rcdetails.aspx?vs=34&amp;sy=2022&amp;lb=H&amp;lsr=2579&amp;txtsessionyear=2022&amp;txtbillnumber=HB1468">Details of House vote 34</a></td><td>02/16/2022</td>
<td><a href="rc_yeahnay.aspx?yn=1&amp;vs=34&amp;sy=2022&amp;lb=H&amp;lsr=2579">276</a></td></tr></table>'''

RESULTS_PAGE = '''<div class="result"><h3>CACR20</h3><p>Session Year 2022</p><ul>
<li><a href="bill_docket.aspx?lsr=2244&amp;sy=2022&amp;txtsessionyear=2022&amp;txttitle=cannabi">Bill Docket for CACR20</a></li>
<li><a href="bill_status.aspx?lsr=2244&amp;sy=2022&amp;txtsessionyear=2022&amp;txttitle=cannabi">Bill Status for CACR20</a></li></ul>
<p><b>Title:</b> relating to personal liberty. Providing that adults shall have the right to possess cannabis for personal consumption.</p>
<dl><dt>G-Status:</dt><dd>HOUSE</dd><dt>House Status:</dt><dd>INEXPEDIENT TO LEGISLATE</dd><dt>Senate Status:</dt><dd></dd>
<dt>Next/Last Comm:</dt><dd>HOUSE CRIMINAL JUSTICE AND PUBLIC SAFETY</dd></dl></div>
<div class="result"><h3>HB1468-FN</h3><p>Session Year 2022</p><ul>
<li><a href="bill_docket.aspx?lsr=2579&amp;sy=2022&amp;txtsessionyear=2022&amp;txttitle=cannabi">Bill Docket<span class="visually-hidden"> for HB1468-FN</span></a></li>
<li><a href="Roll_calls/Billstatus_billrollcalls.aspx?lsr=2579&amp;sy=2022&amp;txtsessionyear=2022&amp;txttitle=cannabi">Roll Calls</a></li></ul>
<p><b>Title:</b> relative to the legalization of cannabis.</p>
<dl><dt>G-Status:</dt><dd>HOUSE</dd><dt>House Status:</dt><dd>LAID ON TABLE</dd></dl></div>
<div class="result"><h3>HB10</h3><ul><li><a href="bill_docket.aspx?lsr=5&amp;sy=2016&amp;txtsessionyear=2016">Bill Docket for HB10</a></li></ul>
<p><b>Title:</b> relative to hemp.</p></div>'''

LIST_URL = nh.ROLLCALLS.format(lsr='2579', sy=2022, bill='HB1468')


class NewHampshireVotes(unittest.TestCase):
    def test_results(self):
        found = nh.parse_results(RESULTS_PAGE)
        self.assertEqual([b['designation'] for b in found], ['CACR20', 'HB1468-FN', 'HB10'])
        self.assertEqual(found[1]['lsr'], '2579')
        self.assertEqual(found[1]['year'], 2022)
        self.assertTrue(found[1]['has_roll_calls'])
        self.assertFalse(found[0]['has_roll_calls'])
        self.assertEqual(found[1]['title'], 'relative to the legalization of cannabis.')
        self.assertEqual(found[0]['house_status'], 'INEXPEDIENT TO LEGISLATE')
        self.assertEqual(nh.condensed('HB1468-FN'), ('HB1468', 'HB 1468'))

    def test_list(self):
        rows = nh.parse_rollcall_list(LIST_PAGE, LIST_URL)
        self.assertEqual(len(rows), 1)
        url, vs, sy, ch, lsr = rows[0]
        self.assertEqual((vs, sy, ch, lsr), (34, 2022, 'H', '2579'))
        self.assertTrue(url.startswith('https://gc.nh.gov/bill_status/legacy/bs2016/Roll_calls/billstatus_rcdetails.aspx?vs=34&sy=2022&lb=H'))

    def record(self):
        bill21 = {'year': 2021, 'bill': 'HB 2', 'title': 'relative to state fees, funds, revenues, and expenditures.',
                  'link': nh.BILL_PAGE.format(lsr='1082', sy=2021, bill='HB2'), 'g_status': 'SIGNED BY GOVERNOR'}
        bill22 = {'year': 2022, 'bill': 'HB 1468', 'title': 'relative to the legalization of cannabis.',
                  'link': nh.BILL_PAGE.format(lsr='2579', sy=2022, bill='HB1468'), 'g_status': 'HOUSE'}
        rolls, people = [], {}
        for bill, ch, page, url in ((bill21, 'S', SENATE_PAGE, 'https://gc.nh.gov/x?vs=439'), (bill22, 'H', HOUSE_PAGE, 'https://gc.nh.gov/x?vs=34')):
            rc, ppl = nh.roll_from(bill, ch, url, nh.parse_details(page))
            rolls.append(rc)
            people.update(ppl)
        return nh.record(rolls, people, {('2022 Session', 'HB 1468'): 'HB1468-FN'}, [])

    def test_record(self):
        rec = self.record()
        self.assertEqual(len(rec['roll_calls']), 2)
        sen = next(r for r in rec['roll_calls'] if r['chamber'] == 'S')
        self.assertTrue(sen['is_passage'])  # conference committee report
        self.assertEqual((sen['yea'], sen['nay']), (2, 1))
        self.assertEqual(sen['printed_tally'], {'yeas': 2, 'nays': 1})
        house = next(r for r in rec['roll_calls'] if r['chamber'] == 'H')
        self.assertFalse(house['is_passage'])  # motion to table
        self.assertEqual([v['vote_text'] for v in house['votes']], ['Yea', 'Nay', 'Excused', 'Not voting'])
        self.assertEqual(house['excused'], 1)
        p = rec['people']['NH-S-perkins-kwoka-rebecca']
        self.assertEqual((p['name'], p['last_name'], p['party'], p['district'], p['county']),
                         ('Rebecca Perkins Kwoka', 'Perkins Kwoka', 'D', 'Senate District 21', 'Rockingham'))
        self.assertIsNone(rec['people']['NH-S-cavanaugh-kevin'].get('county'))
        g = rec['people']['NH-H-aldrich-glen']
        self.assertEqual((g['district'], g['member_id'], g['party_name']), ('Belknap District 2', '377203', 'Republican'))
        b = next(b for b in rec['bills'] if b['bill_number'] == 'HB 1468')
        self.assertEqual(b['designation'], 'HB1468-FN')
        self.assertIn('bill_status.aspx?lsr=2579&sy=2022', b['state_link'])
        self.assertIn('vote_codes', rec['rules'])

    def test_passage(self):
        for m in ('Ought to Pass', 'Ought to Pass with Amendment', 'Concur', 'Conference Committee Report', 'Override Veto'):
            self.assertTrue(nh.passage_of(m), m)
        for m in ('Inexpedient to Legislate', 'Table', 'Lay on Table', 'Interim Study', 'Reconsider', 'Floor Amendment',
                  'Indefinitely Postpone', 'Nonconcur'):
            self.assertFalse(nh.passage_of(m), m)

    def test_reuse(self):
        rec = self.record()
        path = ROOT / 'tests' / '_nh_tmp.json'
        try:
            import json
            path.write_text(json.dumps(rec), encoding='utf-8')
            rolls, people = nh.previous(path)
        finally:
            path.unlink()
        again = nh.record(list(rolls.values()), people, {}, [])
        self.assertEqual(len(again['roll_calls']), 2)
        self.assertEqual({r['roll_call_id'] for r in again['roll_calls']}, {r['roll_call_id'] for r in rec['roll_calls']})
        self.assertEqual(again['people']['NH-H-aldrich-glen']['member_id'], '377203')

    def test_run(self):
        """The whole run on stub pages: search, roll-call list, roll-call page; nothing fetched for bills without roll calls."""
        pages = {nh.SEARCH.format(term='cannabi'): RESULTS_PAGE, LIST_URL: LIST_PAGE}
        detail = nh.parse_rollcall_list(LIST_PAGE, LIST_URL)[0][0]
        pages[detail] = HOUSE_PAGE
        asked = []

        class Stub:
            def __init__(self, delay=0, timeout=0):
                self.log = []

            def text(self, url, **kw):
                asked.append(url)
                if url not in pages:
                    raise OSError('not in stub')
                self.log.append({'url': url, 'read_on': 'today'})
                return pages[url]

        real = nh.vc.Fetcher
        nh.vc.Fetcher = Stub
        try:
            rolls, people, designations, log = nh.run(5, old=({}, {}))
        finally:
            nh.vc.Fetcher = real
        self.assertEqual(len(rolls), 1)
        self.assertEqual(rolls[0]['source'], detail)
        self.assertEqual(rolls[0]['bill'], 'HB 1468')
        self.assertEqual(len(asked), len(nh.TERMS) + 2)
        rec = nh.record(rolls, people, designations, log)
        self.assertEqual(rec['bills'][0]['designation'], 'HB1468-FN')

    def test_page(self):
        html = vote_pages.state_body('NH', 'New Hampshire', self.record())
        self.assertIn('Perkins Kwoka', html)
        self.assertIn('legalization of cannabis', html)
        self.assertIn('gc.nh.gov', html)


if __name__ == '__main__':
    unittest.main()
