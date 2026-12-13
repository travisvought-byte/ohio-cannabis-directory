"""North Carolina votes from ncleg.gov (pipeline/nc_votes.py). RSS items, index rows, transcript layout and keyword line
are trimmed from real pages (2021 session: the bill feed, the Senate vote history, transcript RCS 500 and SB 711's page);
the vote names on the cannabis transcript are cut down and the Noes group is made up in the same layout."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.nc_votes as nc  # noqa: E402
import vote_pages  # noqa: E402

RSS = '''<rss version="2.0"><channel>
    <item>
      <guid isPermaLink="true">https://www.ncleg.gov/BillLookup/2021/H2</guid>
      <link>https://www.ncleg.gov/BillLookup/2021/H2</link>
      <title>HB 2 - Bottlenose Dolphin as State Marine Mammal.</title>
      <description>Last action: Ref To Com On Rules and Operations of the Senate (Senate action)</description>
    </item>
    <item>
      <guid isPermaLink="true">https://www.ncleg.gov/BillLookup/2021/S455</guid>
      <link>https://www.ncleg.gov/BillLookup/2021/S455</link>
      <title>SB 455 - Conform Hemp with Federal Law.</title>
      <description>Last action: Ch. SL 2022-32</description>
    </item>
    <item>
      <guid isPermaLink="true">https://www.ncleg.gov/BillLookup/2021/S711</guid>
      <link>https://www.ncleg.gov/BillLookup/2021/S711</link>
      <title>SB 711 - NC Compassionate Care Act.</title>
      <description>Last action: Ref To Com On Rules, Calendar, and Operations of the House (House action)</description>
    </item>
</channel></rss>'''


def row(rcs, bill, subject, when, aye, no):
    doc = f'<a href="/BillLookup/2021/{bill}">SB {bill[1:]}</a>' if bill else ''
    return f'''<tr>
                <td>{rcs}</td><td>S</td><td>{bill[1:] if bill else ''}</td>
                <td class="text-nowrap">
							{doc}
				</td>
                <td>{subject}</td>
                <td class="text-nowrap">{when}</td>
                <td>PASS</td><td>{aye}</td><td>{no}</td><td>0</td><td>1</td><td>0</td><td>{aye + no}</td>
            </tr>'''


INDEX = ('<table><thead><tr><th>RCS&nbsp;#</th></tr></thead><tbody>' +
         row(53, '', '      UNC Bd of Gov Confirmation of Election', '03/17/2021 4:37 PM', 39, 8) +
         row(566, 'S711', 'NC Compassionate Care Act.      Amendment 1', '06/02/2022 12:16 PM', 2, 0) +
         row(569, 'S711', 'NC Compassionate Care Act.      Third Reading', '06/06/2022 7:14 PM', 2, 1) +
         row(600, 'S2', 'Something Else.      Third Reading', '06/06/2022 7:30 PM', 3, 0) + '</tbody></table>')


def transcript(motion, groups):
    blocks = ''.join(f'''
                        <div class="col-12 col-md-6">
                            <div class="row ncga-row-no-gutters">
                                <div class="col-12"><span class="fw-bold">{head}</span></div>
                                <div class="col-12">{names}</div>
                            </div>
                        </div>''' for head, names in groups)
    return f'''<div class="col-12 col-lg-8"><span class="fw-bold"><a href="/BillLookup/2021/S711">SB 711</a>:</span>&nbsp;&nbsp;NC Compassionate Care Act.    </div>
                    <div class="col-12 col-lg-4"><span class="fw-bold">Vote:</span>&nbsp;&nbsp;{motion}</div>
                            <div class="col-12"><span class="fw-bold">Roll Call</span> #569</div>
                            <div class="col-12"><span class="fw-bold">Outcome:</span> PASS</div>
                            <div class="col-12"><span class="fw-bold">Time:</span> 6/6/2022 7:14 p.m.</div>
                            <div class="col-12 col-md-6"><span class="fw-bold">Total votes:</span> 3</div>
                            <div class="col-12 col-md-6"><span class="fw-bold">Ayes:</span> 2</div>
                            <div class="col-12 col-md-6"><span class="fw-bold">Noes:</span> 1</div>
                            <div class="col-12 col-md-6"><span class="fw-bold">Excused Absence:</span> 1</div>
                    <div class="row ncga-row-no-gutters mt-3">{blocks}
                    </div>'''


THIRD = transcript('Third Reading', [('Ayes (Democrat)', 'D. Davis; deViere'), ('Noes (Republican)', 'T. Alexander'),
                                     ('Excused Absence (Republican)', 'Rabon')])
AMEND = transcript('Amendment 1', [('Ayes (Democrat)', 'D. Davis'), ('Ayes (Republican)', 'Rabon')])
BILL_PAGE = '''<div class="col-4 col-sm-3 col-xl-2  text-end pad-row misc-info-label">Keywords:</div>
    <div class="col-8 col-sm-9 col-xl-10  text-start scroll-column" tabindex="0">AGRICULTURE; CASH CROPS; MARIJUANA; PATIENT RIGHTS; MEDICAL CANNABIS COMN.</div>'''


class NorthCarolinaVotes(unittest.TestCase):
    def test_parsers(self):
        bills = nc.parse_rss(RSS)
        self.assertEqual(sorted(bills), ['H2', 'S455', 'S711'])
        self.assertEqual(bills['S455'], {'bill': 'SB 455', 'title': 'Conform Hemp with Federal Law.',
                                         'link': 'https://www.ncleg.gov/BillLookup/2021/S455', 'status': 'Ch. SL 2022-32'})
        self.assertEqual([k for k, b in bills.items() if nc.vc.CANNABIS.search(b['title'])], ['S455'])
        ix = nc.parse_index(INDEX)
        self.assertEqual([r['rcs'] for r in ix], [53, 566, 569, 600])
        self.assertIsNone(ix[0]['bill_key'])
        self.assertEqual(ix[2]['tally']['aye'], 2)
        tr = nc.parse_transcript(THIRD)
        self.assertEqual(tr['motion'], 'Third Reading')
        self.assertEqual(tr['votes'], [('Yea', 'Democrat', 'D. Davis'), ('Yea', 'Democrat', 'deViere'),
                                       ('Nay', 'Republican', 'T. Alexander'), ('Absent', 'Republican', 'Rabon')])
        self.assertEqual(tr['tally'], {'total': 3, 'yea': 2, 'nay': 1, 'excused_absence': 1})
        self.assertIn('MARIJUANA', nc.keywords_of(BILL_PAGE))
        self.assertEqual(nc.session_name('2017E2'), '2017-2018 Session, Extra Session 2')

    def test_passage(self):
        for m in ('Third Reading', 'Concur', 'Conference Report Second Reading For Adoption', 'Veto Override'):
            self.assertTrue(nc.passage_of(m), m)
        for m in ('Second Reading', 'Amendment 1', 'Amendment 2  Motion 1 To Table', 'Do Not Concur', 'Motion 11 To Adjourn'):
            self.assertFalse(nc.passage_of(m), m)

    def run_stub(self):
        pages = {nc.RSS.format(session='2021'): RSS, nc.INDEX.format(session='2021', ch='S'): INDEX,
                 nc.INDEX.format(session='2021', ch='H'): '<table></table>',
                 nc.BILL_PAGE.format(session='2021', bill='S711'): BILL_PAGE,
                 nc.TRANSCRIPT.format(session='2021', ch='S', rcs=566): AMEND,
                 nc.TRANSCRIPT.format(session='2021', ch='S', rcs=569): THIRD}
        asked = []

        class Stub:
            def __init__(self, delay=0, timeout=0):
                self.log = []

            def text(self, url, **kw):
                asked.append(url)
                if url not in pages:
                    raise OSError('not in stub')
                return pages[url]

        real = nc.vc.Fetcher
        nc.vc.Fetcher = Stub
        try:
            out = nc.run(5, ['2021'])
        finally:
            nc.vc.Fetcher = real
        return out, asked

    def test_run(self):
        (rolls, people, matched_on, log), asked = self.run_stub()
        self.assertEqual(len(rolls), 2)  # SB 711 matched on its keywords; RCS 600 (another bill) not read
        self.assertNotIn(nc.TRANSCRIPT.format(session='2021', ch='S', rcs=600), asked)
        rec = nc.record(rolls, people, matched_on, log)
        self.assertEqual(rec['bills'][0]['bill_number'], 'SB 711')
        self.assertTrue(rec['bills'][0]['matched_on'].startswith('keywords: MARIJUANA'))
        self.assertEqual(rec['bills'][0]['state_link'], 'https://www.ncleg.gov/BillLookup/2021/S711')
        third = next(r for r in rec['roll_calls'] if 'Third' in r['desc'])
        self.assertTrue(third['is_passage'])
        self.assertEqual((third['yea'], third['nay'], third['absent']), (2, 1, 1))
        self.assertEqual(third['state_link'], 'https://www.ncleg.gov/Legislation/Votes/RollCallVoteTranscript/2021/S/569')
        amend = next(r for r in rec['roll_calls'] if 'Amendment' in r['desc'])
        self.assertFalse(amend['is_passage'])
        p = rec['people']['NC-S-d-davis']
        self.assertEqual((p['name'], p['last_name'], p['party'], p['party_name'], p['district']), ('D. Davis', 'Davis', 'D', 'Democrat', None))
        self.assertEqual(rec['sessions'][0]['session_name'], '2021-2022 Session')

    def test_page(self):
        (rolls, people, matched_on, log), _ = self.run_stub()
        html = vote_pages.state_body('NC', 'North Carolina', nc.record(rolls, people, matched_on, log))
        self.assertIn('Compassionate Care', html)
        self.assertIn('ncleg.gov', html)
        self.assertIn('deViere', html)


if __name__ == '__main__':
    unittest.main()
