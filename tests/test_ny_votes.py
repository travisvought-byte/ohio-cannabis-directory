"""New York votes from the Assembly's own bill pages (pipeline/ny_votes.py), on trimmed real markup (A01248 and S00854,
2021 term, read from nyassembly.gov on December 13, 2026) and a made-up bill-list row in the layout public scrapers
describe."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ny_votes as ny  # noqa: E402
from pipeline import votes_common as vc  # noqa: E402
import vote_pages  # noqa: E402

TD = '<td style="padding-left:5px;padding-right:5px;">{}</td>'
COMMITTEE_ROWS = ''.join('<tr>' + ''.join(TD.format(c) for c in row) + '</tr>' for row in (
    ('Dinowitz', 'Aye', 'Morinello', 'Nay', '', '', '', '', '', ''),
    ('Pretlow', 'Aye', 'Giglio', 'Nay', '', '', '', '', '', ''),
    ("O'Donnell", 'Absent', '', '', '', '', '', '', '', '')))
A_PAGE = (
    "<h3 id='jump_to_Actions'>A01248 Actions:</h3><pre>03/30/2021 substituted by s854a\n</pre>"
    "<hr size=1><h3 class='pagebreak' id='jump_to_Committee&nbspVotes'>A01248 Committee&nbspVotes:</h3><pre>"
    '<table style="width:40%;" border=0 cellspacing=0 cellpadding=0><caption style="text-align:left;margin-bottom:15px;">'
    '<span style="float-right"><label style="padding-right:5px;"><b>Committee:</b></label><span style=""><b>CODES   Chair:Dinowitz      '
    '</b></span></span>\n<span style="padding-right:5px;">DATE:</span><span style="padding-right:10px;">03/30/2021</b></span>'
    '<span style="float-right"><span style="padding-right:5px;"><b>AYE/NAY:</b></span><span style=""><b>15/6  Action: Favorable refer '
    'to committee Ways and Means        </b></span></span></caption>' + COMMITTEE_ROWS + '</table><br /></pre>'
    "<a href='#' style='font-style:italic;font-size:smaller;'>Go to top</a><hr size=1><h3 class='pagebreak' "
    "id='jump_to_Floor&nbspVotes'>A01248 Floor&nbspVotes:</h3><div class='floor-vote-container'><i>There are no Assembly votes for "
    "this bill in this legislative session.</i></div>")
VN = "<div class='vote-name'><div class='vote' >{}      </div><div class='name'>{} </div></div>"
S_PAGE = (
    "<h3 id='jump_to_Committee&nbspVotes'>S00854 Committee&nbspVotes:</h3><pre></pre><a href='#'>Go to top</a><hr size=1>"
    "<h3 class='pagebreak' id='jump_to_Floor&nbspVotes'>S00854 Floor&nbspVotes:</h3><div class='floor-vote-container'>"
    '<table style="width:90%;" border=0 cellspacing=0 cellpadding=0><caption style="text-align:left;margin-bottom:15px;">'
    '<span style="padding-right:5px;">DATE:</span><span style="padding-right:10px;">03/30/2021</span><span style="padding-right:5px;">'
    'Assembly Vote</span><span style="padding-right:170px;">&nbsp;</span><span><span style="">                           YEA/NAY: 94/56'
    '</span></span></caption></table>'
    + ''.join(VN.format(v, n) for v, n in (('Yes', 'Abbate'), ('No', 'Lalor'), ('ER', 'Giglio JA'), ('Yes', 'Mr. Speaker')))
    + '</div>')
LIST = ('<a href="?bn=A01248&term=2021">A01248</a> Enacts the marihuana regulation and taxation act<br>'
        '<a href="?bn=A01249&term=2021">A01249</a> Relates to school bus safety<br>'
        '<a href="?bn=S00854&term=2021">S00854</a> Enacts the marihuana regulation and taxation act<br>')


class NewYorkVotes(unittest.TestCase):
    def record(self):
        people, unknown = {}, set()
        listing = ny.parse_list(LIST)
        bills = {bn: d for bn, d in listing.items() if vc.CANNABIS.search(d)}
        rolls = ny.bill_rolls(A_PAGE, 'A01248', 2021, bills['A01248'], people, unknown)
        rolls += ny.bill_rolls(S_PAGE, 'S00854', 2021, bills['S00854'], people, unknown)
        self.assertEqual(unknown, set())
        return vc.build_record('NY', rolls, people, {'name': 'NY Assembly', 'url': ny.BASE, 'note': 'test'},
                               {'vote_codes': ny.VOTE_CODES, 'passage': ny.PASSAGE_RULE})

    def test_list(self):
        listing = ny.parse_list(LIST)
        self.assertEqual(sorted(listing), ['A01248', 'A01249', 'S00854'])
        self.assertEqual(listing['A01249'], 'Relates to school bus safety')
        self.assertEqual(ny.substitutes(A_PAGE), ['S00854'])
        self.assertEqual(ny.term_of(2026), 2025)
        self.assertEqual(ny.bill_label('A01248'), 'A1248')

    def test_record(self):
        rec = self.record()
        self.assertEqual(sorted(b['bill_number'] for b in rec['bills']), ['A1248', 'S854'])
        self.assertEqual(len(rec['roll_calls']), 2)
        comm = next(r for r in rec['roll_calls'] if r['desc'].startswith('Committee'))
        self.assertEqual((comm['yea'], comm['nay'], comm['absent']), (2, 2, 1))
        self.assertFalse(comm['is_passage'])
        self.assertEqual(comm['printed_tally'], {'yea': 15, 'nay': 6})
        floor = next(r for r in rec['roll_calls'] if r['desc'].startswith('Floor'))
        self.assertTrue(floor['is_passage'])
        self.assertEqual((floor['date'], floor['yea'], floor['nay'], floor['excused']), ('2021-03-30', 2, 1, 1))
        self.assertIn('bn=S00854&term=2021', floor['source_file'])
        self.assertEqual(rec['sessions'][0]['session_name'], '2021-2022 Regular Session')
        speaker = rec['people']['NY-A-mr-speaker']
        self.assertEqual((speaker['name'], speaker['party'], speaker['district']), ('Mr. Speaker', None, None))
        self.assertTrue(all(v['vote_text'] in vc.VOTE_TEXTS for r in rec['roll_calls'] for v in r['votes']))

    def test_page(self):
        html = vote_pages.state_body('NY', 'New York', self.record())
        self.assertIn('marihuana regulation and taxation act', html)
        self.assertIn('nyassembly.gov', html)


if __name__ == '__main__':
    unittest.main()
