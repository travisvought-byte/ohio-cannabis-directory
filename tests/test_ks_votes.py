"""Kansas votes from the Legislature's own site (pipeline/ks_votes.py), on trimmed real snippets, with no network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ks_votes as ks  # noqa: E402
import pipeline.votes_common as vc  # noqa: E402
import vote_pages  # noqa: E402

DATA_JS = ('var measures_data = [{"measures_url":"/li_2018/b2017_18/measures/sb178/","billno":"sb178","display_text":'
           '"SB178 - Legalizing limited use of marijuana and authorizing the department of revenue to adopt rules and '
           'regulations related thereto."},{"measures_url":"/li_2018/b2017_18/measures/sb179/","billno":"sb179",'
           '"display_text":"SB179 - Concerning school buses."}];')

BILL_PAGE = '''<h3>Short Title</h3>
            <p class="truncated_text">House Substitute for SB 158 by Committee on Federal and State Affairs - Creating the Kansas medical marijuana regulation act.</p>
<table class="bottom"><tbody class="tab-content-sub" id="history-tab-1">
                    <tr>
                        <td>Thu, May 6, 2021</td>
                      <td>House</td>
                      <td>Emergency Final Action - Substitute passed as amended; <a href="/li_2022/b2021_22/measures/vote_view/je_20210506153709_197650/"> Yea: 79 Nay: 42</a>
                      </td>
                      <td class="doc_icons"></td>
              <td>1400</td>
                    </tr>
                    <tr>
                        <td>Thu, May 6, 2021</td>
                      <td>House</td>
                      <td>Committee of the Whole - Amendment by <a href="/li_2022/b2021_22/members/rep_smith_eric_1/"> Representative Smith, E.</a> was rejected <a href="/li_2022/b2021_22/measures/vote_view/je_20210506141151_247231/"> Yea: 37 Nay: 81</a> </td>
                      <td class="doc_icons"></td>
              <td>1392</td>
                    </tr>
                    <tr>
                        <td>Mon, May 23, 2022</td>
                      <td>Senate</td>
                      <td>Died in Committee</td>
                      <td class="doc_icons"></td>
              <td></td>
                    </tr>
</tbody></table>'''

VOTE_PAGE = '''<h3>House - Emergency Final Action - Substitute passed as amended;   -  05/06/2021</h3>

<h3>
	On roll call the vote was:
</h3>
	<h3>
		Yea - (3):
	</h3>
	     <a href="/li_2022/b2021_22/members/rep_alcala_john_1/">Alcala, </a>
	     <a href="/li_2022/b2021_22/members/rep_carpenter_blake_1/">B. Carpenter, </a>
	     <a href="/li_2022/b2021_22/members/rep_carpenter_will_1/">W. Carpenter, </a>
	<h3>
		Nay - (1):
	</h3>
	     <a href="/li_2022/b2021_22/members/rep_arnberger_tory_1/">Arnberger, </a>
	<h3>
		Present but not Voting - (0):
	</h3>
	<h3>
		Absent and Not Voting - (1):
	</h3>
	     <a href="/li_2022/b2021_22/members/rep_awerkamp_francis_1/">Awerkamp, </a>
	<h3>
		Not Voting - (0):
	</h3>
</div>'''

MEMBER_PAGE = '<h1>Representative John Alcala</h1>\n<h3>District 57 - Democrat</h3>'

API_VOTE_ROW = {"apn": "b2025_26/year2/house/legislative_days/day054_20260410/vote_records/0437_SB430.odt", "bill_no": "SB430",
                "chamber": "house", "rcs_num": "0437", "session_day": "54", "motion": "",
                "tally": {"yea": 78, "nay": 44, "present": 0, "absent": 3, "not_voting": 0}, "occurred": "2026-04-10T22:04:58Z",
                "journal_element": {"action_label": "Conference Committee Report was adopted;",
                                    "occurred": "2026-04-10T22:04:58+00:00", "chamber": "house"}}
API_LEGISLATOR = {"kpid": "rep_alcala_john_1", "biennium": "b2025_26", "chamber": "house", "first_name": "John",
                  "last_name": "Alcala", "full_name": "John Alcala", "party": "Democrat", "district": "57", "county": "Shawnee"}


class KansasVotes(unittest.TestCase):
    def test_measure_list(self):
        bills = ks.parse_measure_list(DATA_JS)
        self.assertEqual(sorted(bills), ['SB 178', 'SB 179'])
        self.assertEqual(bills['SB 178']['url'], 'https://www.kslegislature.gov/li_2018/b2017_18/measures/sb178/')
        self.assertTrue(vc.CANNABIS.search(bills['SB 178']['title']))
        self.assertFalse(vc.CANNABIS.search(bills['SB 179']['title']))
        page = '<script src="/li_2018/m/js/data/house_members_list_li_2018.js"></script><script src="/li_2018/m/js/data/bills_li_2018.js"></script>'
        self.assertEqual(ks.data_scripts(page), ['/li_2018/m/js/data/bills_li_2018.js'])

    def test_bill_and_vote_pages(self):
        title, rows = ks.parse_bill_page(BILL_PAGE, 'https://www.kslegislature.gov/li_2022/b2021_22/measures/sb158/')
        self.assertIn('Kansas medical marijuana regulation act', title)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]['url'], 'https://www.kslegislature.gov/li_2022/b2021_22/measures/vote_view/je_20210506153709_197650/')
        v = ks.parse_vote_page(VOTE_PAGE)
        self.assertEqual((v['chamber'], v['date']), ('H', '2021-05-06'))
        self.assertEqual(v['motion'], 'Emergency Final Action - Substitute passed as amended;')
        self.assertEqual(dict(v['votes']), {'rep_alcala_john_1': 'Yea', 'rep_carpenter_blake_1': 'Yea', 'rep_carpenter_will_1': 'Yea',
                                            'rep_arnberger_tory_1': 'Nay', 'rep_awerkamp_francis_1': 'Absent'})
        self.assertEqual(v['names']['rep_carpenter_blake_1'], 'B. Carpenter')
        self.assertTrue(ks.passage(v['motion']))
        self.assertFalse(ks.passage(rows[1]['action']))
        self.assertTrue(ks.passage('Conference Committee Report was adopted;'))
        m = ks.parse_member_page(MEMBER_PAGE)
        self.assertEqual((m['name'], m['district'], m['party_name']), ('John Alcala', '57', 'Democrat'))

    def test_api_pieces(self):
        self.assertEqual(ks.api_date(API_VOTE_ROW), '2026-04-10')
        p = ks.person_from('rep_alcala_john_1', API_LEGISLATOR)
        self.assertEqual((p['name'], p['party'], p['district'], p['role']), ('John Alcala', 'D', 'HD-57', 'Rep'))
        shapes = [{'yea': ['rep_a_b_1'], 'nay': [{'kpid': 'rep_c_d_1', 'name': 'D'}], 'absent': []},
                  {'members': [{'kpid': 'rep_a_b_1', 'stance': 'yea'}, {'kpid': 'rep_c_d_1', 'stance': 'not_voting'}]}]
        self.assertEqual(ks.detail_votes(shapes[0]), [('rep_a_b_1', 'Yea'), ('rep_c_d_1', 'Nay')])
        self.assertEqual(ks.detail_votes(shapes[1]), [('rep_a_b_1', 'Yea'), ('rep_c_d_1', 'Not voting')])

    def record(self):
        title, rows = ks.parse_bill_page(BILL_PAGE, 'https://www.kslegislature.gov/li_2022/b2021_22/measures/sb158/')
        v = ks.parse_vote_page(VOTE_PAGE)
        rolls = [{'session_name': '2021-2022 Regular Sessions', 'year_start': 2021, 'year_end': 2022, 'bill': 'SB 158',
                  'title': title, 'bill_link': 'https://www.kslegislature.gov/li_2022/b2021_22/measures/sb158/',
                  'date': v['date'], 'chamber': v['chamber'], 'committee': None, 'motion': v['motion'], 'source': rows[0]['url'],
                  'votes': v['votes'], 'passage': ks.passage(v['motion']), 'tally': v['tally']}]
        people = {k: ks.person_from(k, {}, v['names'][k]) for k in v['names']}
        people['rep_alcala_john_1'] = ks.person_from('rep_alcala_john_1', ks.parse_member_page(MEMBER_PAGE))
        return vc.build_record('KS', rolls, people, ks.SOURCE, ks.RULES)

    def test_record(self):
        rec = self.record()
        rc = rec['roll_calls'][0]
        self.assertEqual((rc['yea'], rc['nay'], rc['absent']), (3, 1, 1))
        self.assertTrue(rc['is_passage'])
        self.assertEqual(rec['people']['KS-rep_alcala_john_1']['party'], 'D')
        self.assertEqual(rec['people']['KS-rep_carpenter_will_1']['last_name'], 'Carpenter')
        self.assertIsNone(rec['people']['KS-rep_arnberger_tory_1']['party'])
        self.assertTrue(all(v['vote_text'] in vc.VOTE_TEXTS for v in rc['votes']))

    def test_page(self):
        html = vote_pages.state_body('KS', 'Kansas', self.record())
        self.assertIn('John Alcala', html)
        self.assertIn('kslegislature.gov', html)


if __name__ == '__main__':
    unittest.main()
