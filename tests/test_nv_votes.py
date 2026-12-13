"""Nevada votes from NELIS (pipeline/nv_votes.py). The bill list and member list rows are trimmed from real NELIS pages
(81st2021); the Votes tab, vote panel and member-vote fragments are made up in the layout NELIS serves."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.nv_votes as nv  # noqa: E402
import vote_pages  # noqa: E402

ROW = ('<input data-val="true" id="ListItems_{i}__ContentKey" name="ListItems[{i}].ContentKey" type="hidden" value="{k}" />\t\t<div class="row">\n'
       '\t\t\t<div class="col-md-1 text-center my-2 my-md-0">\n\t\t\t\t\t<a id="{b}" href="/App/NELIS/REL/81st2021/Bill/{k}/Overview">{b}</a>\n'
       '\t\t\t</div>\n\t\t\t<div class="col-md-10 my-2 my-md-0 ">\n\t\t\t\t{t}\n\n\n\t\t\t</div>\n\t\t</div>\n\t\t<hr />\n')
LIST = ('<div id="billTab"><div id="divList">'
        + ROW.format(i=147, k=7477, b='AB148', t='Revises provisions governing mining. (BDR&#160;46-134)')
        + ROW.format(i=148, k=7478, b='AB149', t='Requires the Cannabis Compliance Board to create an electronic database containing certain '
                     'information relating to testing conducted by cannabis independent testing laboratories. (BDR&#160;56-693)')
        + '</div></div>')

ASSEMBLY = '''<table><tbody>
<tr class="thisRow listRow #ROWCLASS#">
 <td class="pl-1"><a href="/App/Legislator/A/Assembly/81st2021/30"><img src="https://leg.state.nv.us/Session/81st2021/legislators/Assembly/Images/Anderson.Natha.375.jpg" alt="Anderson, Natha C." /></a></td>
 <td data-order="Anderson, Natha C." class="text-center"><span style="padding-left: 0.2rem"><a href="/App/Legislator/A/Assembly/81st2021/30">Anderson, Natha C.<br /></a></span></td>
 <td data-order="Democratic" class="text-center"><a href="/App/Legislator/A/Assembly/81st2021/30">Democratic</a></td>
 <td data-order="No. 30" class="text-center"><a href="/App/Legislator/A/Assembly/81st2021/30">No. 30</a></td>
 <td data-order="Washoe (Part)" class="text-center"><a href="/App/Legislator/A/Assembly/81st2021/30">Washoe (Part)</a></td>
</tr>
<tr class="thisRow"><td colspan="5"><a href="/App/Legislator/A/Assembly/81st2021/30"><span>Currently Serving</span></a></td></tr>
<tr class="thisRow listRow #ROWCLASS#">
 <td class="pl-1"><a href="/Session/Legislator/Benitez-Thompson149.pdf"><img src="https://leg.state.nv.us/Session/81st2021/legislators/Assembly/Images/BenitezThompson.Teresa.149.jpg" alt="Benitez-Thompson, Teresa" /></a></td>
 <td data-order="Benitez-Thompson, Teresa" class="text-center"><span style="padding-left: 0.2rem"><a href="/Session/Legislator/Benitez-Thompson149.pdf">Benitez-Thompson, Teresa<br />Majority Floor Leader</a></span></td>
 <td data-order="Democratic" class="text-center"><a href="/Session/Legislator/Benitez-Thompson149.pdf">Democratic</a></td>
 <td data-order="No. 27" class="text-center"><a href="/Session/Legislator/Benitez-Thompson149.pdf">No. 27</a></td>
 <td data-order="Washoe (Part)" class="text-center"><a href="/Session/Legislator/Benitez-Thompson149.pdf">Washoe (Part)</a></td>
</tr>
<tr class="thisRow"><td colspan="5">Served in the Nevada Assembly from <a href="/session/legislator/Benitez-Thompson149.pdf">2010-2022</a>.</td></tr>
</tbody></table>'''
SENATE = ASSEMBLY.replace('Assembly', 'Senate').replace('Anderson, Natha C.', 'Stone, Jeff').replace('Anderson.Natha.375', 'Stone.Jeff.401') \
    .replace('Democratic', 'Republican', 1).replace('Benitez-Thompson, Teresa', 'Buck, Carrie').replace('BenitezThompson.Teresa.149', 'Buck.Carrie.402') \
    .replace('Benitez-Thompson149', 'Buck402')

TAB = '<div id="vote-revisions"><ul><li><a href="/App/NELIS/REL/81st2021/Bill/GetBillVotes?billKey=7478&amp;voteTypeId=3">Final Passage</a></li></ul></div>'
PANELS = '''<div id="billVoteWidget" class="row p-2 mx-0">
<div class="col-sm-12 col-md"><h2 class="h4">Assembly (1st Reprint)</h2>
<div class="vote-revision"><ul class="list-unstyled"><li>Passed <strong>Yes</strong> (Constitutional Majority)</li><li>Date Wednesday, April 21, 2021</li></ul>
<h3 class="h5">Votes</h3><ul class="list-unstyled">
<li class="panelAllVoters"><a href="/App/NELIS/REL/81st2021/Bill/GetBillVoteMembers?voteKey=1111&amp;voteResultPanel=All">All: 2</a></li>
<li><a href="/App/NELIS/REL/81st2021/Bill/GetBillVoteMembers?voteKey=1111&amp;voteResultPanel=Yea">Yea: 1</a></li>
<li><a href="/App/NELIS/REL/81st2021/Bill/GetBillVoteMembers?voteKey=1111&amp;voteResultPanel=Nay">Nay: 0</a></li>
<li><a href="/App/NELIS/REL/81st2021/Bill/GetBillVoteMembers?voteKey=1111&amp;voteResultPanel=Excused">Excused: 1</a></li>
<li><a href="/App/NELIS/REL/81st2021/Bill/GetBillVoteMembers?voteKey=1111&amp;voteResultPanel=NotVoting">Not Voting: 0</a></li>
<li><a href="/App/NELIS/REL/81st2021/Bill/GetBillVoteMembers?voteKey=1111&amp;voteResultPanel=Absent">Absent: 0</a></li></ul></div></div>
<div class="col-sm-12 col-md"><h2 class="h4">Senate (1st Reprint)</h2>
<div class="vote-revision"><ul class="list-unstyled"><li>Passed <strong>No</strong></li><li>Date Monday, May 17, 2021</li></ul>
<ul class="list-unstyled"><li class="panelAllVoters"><a href="/App/NELIS/REL/81st2021/Bill/GetBillVoteMembers?voteKey=2222&amp;voteResultPanel=All">All: 2</a></li>
<li><a href="#">Yea: 0</a></li><li><a href="#">Nay: 2</a></li></ul></div></div></div>'''
MEMBERS_A = '<div class="vote">\n  Anderson, Natha (Yea )\n</div><div class="vote">\n  Benitez-Thompson, Teresa (Excused )\n</div>'
MEMBERS_S = '<div class="row"><span class="vote"> Buck, Carrie (Nay ) </span><span class="vote"> Stone, Jeff (Nay ) </span></div>'

S = 'https://www.leg.state.nv.us/App/NELIS/REL/81st2021'
PAGES = {
    nv.LIST.format(s='81st2021'): LIST,
    nv.VOTES_TAB.format(s='81st2021', k='7478'): TAB,
    f'{S}/Bill/GetBillVotes?billKey=7478&voteTypeId=3': PANELS,
    f'{S}/Bill/GetBillVoteMembers?voteKey=1111&voteResultPanel=All': MEMBERS_A,
    f'{S}/Bill/GetBillVoteMembers?voteKey=2222&voteResultPanel=All': MEMBERS_S,
    nv.ROSTER.format(house='Assembly', s='81st2021'): ASSEMBLY,
    nv.ROSTER.format(house='Senate', s='81st2021'): SENATE,
}


class FakeFetcher:
    def __init__(self, delay=1.0):
        self.log, self.asked = [], []

    def text(self, url, **kw):
        self.asked.append(url)
        if url not in PAGES:
            raise OSError(f'404 {url}')
        self.log.append({'url': url, 'read_on': '2026-12-13', 'bytes': len(PAGES[url])})
        return PAGES[url]


class NevadaVotes(unittest.TestCase):
    def setUp(self):
        self._fetcher = nv.Fetcher
        nv.Fetcher = FakeFetcher

    def tearDown(self):
        nv.Fetcher = self._fetcher

    def test_parsers(self):
        bills = nv.parse_bill_list(LIST)
        self.assertEqual([b['bill'] for b in bills], ['AB148', 'AB149'])
        self.assertEqual([b['bill'] for b in bills if nv.CANNABIS.search(b['text'])], ['AB149'])
        self.assertTrue(bills[1]['title'].endswith('(BDR 56-693)'))
        panels = nv.parse_vote_panels(PANELS, f'{S}/Bill/GetBillVotes?billKey=7478&voteTypeId=3')
        self.assertEqual([(p['chamber'], p['date'], p['passed']) for p in panels], [('A', '2021-04-21', True), ('S', '2021-05-17', False)])
        self.assertEqual(panels[0]['tally'], {'yea': 1, 'nay': 0, 'excused': 1, 'not voting': 0, 'absent': 0})
        self.assertEqual(nv.parse_vote_members(MEMBERS_S), [('Buck, Carrie', 'Nay'), ('Stone, Jeff', 'Nay')])
        roster = nv.parse_roster(ASSEMBLY, 'A')
        self.assertEqual(roster[nv.norm('Benitez-Thompson, Teresa')]['leadership'], 'Majority Floor Leader')
        self.assertEqual(nv.match_member('Anderson, Natha', roster)['member_number'], '375')

    def test_record(self):
        rec = nv.run(today=nv.date(2026, 12, 13))
        self.assertEqual(len(rec['roll_calls']), 2)
        self.assertEqual([b['bill_number'] for b in rec['bills']], ['AB149'])
        self.assertEqual(rec['bills'][0]['state_link'], f'{S}/Bill/7478/Overview')
        house = next(r for r in rec['roll_calls'] if r['chamber'] == 'A')
        self.assertTrue(house['is_passage'])
        self.assertEqual((house['yea'], house['excused'], house['nv']), (1, 1, 1))
        self.assertEqual(house['state_link'], f'{S}/Bill/GetBillVoteMembers?voteKey=1111&voteResultPanel=All')
        anderson = rec['people']['NV-m375']
        self.assertEqual((anderson['name'], anderson['party'], anderson['district']), ('Natha C. Anderson', 'D', 'Assembly District 30'))
        self.assertEqual(rec['people']['NV-m401']['party'], 'R')
        for p in rec['people'].values():
            self.assertTrue(p['name'])
        for rc in rec['roll_calls']:
            self.assertTrue(all(v['vote_text'] in nv.build_record.__globals__['VOTE_TEXTS'] for v in rc['votes']))

    def test_page(self):
        html = vote_pages.state_body('NV', 'Nevada', nv.run(today=nv.date(2026, 12, 13)))
        self.assertIn('Natha C. Anderson', html)
        self.assertIn('Cannabis Compliance Board', html)
        self.assertIn('leg.state.nv.us', html)


if __name__ == '__main__':
    unittest.main()
