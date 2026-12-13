"""Virginia votes from LIS (pipeline/va_votes.py). The bill page history and the floor vote layout are trimmed from real
legacylis.virginia.gov pages (2021 SB1406, 2020 HB972); the list, committee and member pages and the 2025 data-file rows
are made up in the layout LIS serves, with fewer members."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.va_votes as va  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS  # noqa: E402

L = va.LEG
LIST = ('<h2>2021 SESSION</h2><h4>BILL LIST: ALL</h4><ul class="linkSect">'
        '<li><a href="/cgi-bin/legp604.exe?211+sum+HB1814">HB 1814</a> Garnishment of wages; protected portion of disposable earnings.</li>'
        '<li><a href="/cgi-bin/legp604.exe?211+sum+SB1406">SB 1406</a> Marijuana; legalization of simple possession, penalties.</li>'
        '</ul><a href="/cgi-bin/legp604.exe?211+lst+ALL+SB1406">More...</a>')
LIST_MORE = '<ul class="linkSect"><li><a href="/cgi-bin/legp604.exe?211+sum+SB1406">SB 1406</a> Marijuana; legalization of simple possession, penalties.</li></ul>'
BILL = '''<h2>2021 SESSION</h2>
<h3 class="topLine">SB  1406 Marijuana; legalization of simple possession, penalties.
</h3>
<h4>HISTORY</h4><ul class="linkSect">
<li>01/13/21 &nbsp;Senate: Prefiled and ordered printed; offered 01/13/21 21101512D</a></li>
<li><a href="/cgi-bin/legp604.exe?211+com+S09">01/13/21 &nbsp;Senate: Referred to Committee on Rehabilitation and Social Services</a></li>
<li><a href="/cgi-bin/legp604.exe?211+vot+S09V0017+SB1406">01/22/21 &nbsp;Senate: Reported from Rehabilitation and Social Services with substitute (8-Y 7-N)</a></li>
<li><a href="/cgi-bin/legp604.exe?211+vot+SV0293SB1406+SB1406">02/03/21 &nbsp;Senate: Constitutional reading dispensed (39-Y 0-N)</a></li>
<li><a href="/cgi-bin/legp604.exe?211+vot+SV0370SB1406+SB1406">02/05/21 &nbsp;Senate: Read third time and passed Senate (23-Y 15-N)</a></li>
<li><a href="/cgi-bin/legp604.exe?211+com+H11">02/07/21 &nbsp;House: Referred to Committee on General Laws</a></li>
</ul>'''
COMMITTEE_VOTE = ('<h3 class="topLine">SB  1406 Marijuana; legalization of simple possession, penalties.\n</h3><br>'
                  '<font size=3><b>01/22/21 &nbsp;Senate: Reported from Rehabilitation and Social Services with substitute (8-Y 7-N)<br>\n</b></font><hr>\n<p>\n'
                  'YEAS--Favola, Locke--2.\n<p>\nNAYS--Hanger--1.\n<p>\nABSTENTIONS--0.\n<p>\n')
FLOOR_VOTE = ('<h3 class="topLine">SB  1406 Marijuana; legalization of simple possession, penalties.\n</h3>\n<br>\n'
              '<font size=3><b>floor: 02/05/21 &nbsp;Senate: Read third time and passed Senate (23-Y 15-N)<br>\n</b></font>\n<hr>\n<p>\n'
              'YEAS--Favola, Locke,\nEbbin--3.\n<p>\nNAYS--Hanger--1.\n<p>\nRULE 36--0.\n<p>\nNOT VOTING--Stuart--1.\n')
COMMITTEE = ('<h3>Rehabilitation and Social Services</h3><ul><li><a href="/cgi-bin/legp604.exe?211+mbr+S86">Favola</a> (Chair)</li>'
             '<li><a href="/cgi-bin/legp604.exe?211+mbr+S47">Hanger</a></li><li><a href="/cgi-bin/legp604.exe?211+mbr+S67">Locke</a></li>'
             '<li><a href="/cgi-bin/legp604.exe?211+mbr+S78">Stuart</a></li></ul>')
MEMBER = '<h2>2021 SESSION</h2><h3 class="topLine">Senator {name} ({party}) - Senate District {d}</h3>'
PAGES = {
    f'{L}?ses=211&typ=lst&val=ALL': LIST,
    f'{L}?ses=211&typ=lst&val=ALL+SB1406': LIST_MORE,
    f'{L}?ses=211&typ=bil&val=sb1406': BILL,
    f'{L}?ses=211&typ=vot&val=S09V0017': COMMITTEE_VOTE,
    f'{L}?ses=211&typ=vot&val=SV0370SB1406': FLOOR_VOTE,
    f'{L}?ses=211&typ=com&val=S09': COMMITTEE,
    f'{L}?ses=211&typ=mbr&val=S86': MEMBER.format(name='Barbara A. Favola', party='D', d=31),
    f'{L}?ses=211&typ=mbr&val=S47': MEMBER.format(name='Emmett W. Hanger, Jr.', party='R', d=24),
    f'{L}?ses=211&typ=mbr&val=S67': MEMBER.format(name='Mamie E. Locke', party='D', d=2),
    f'{L}?ses=211&typ=mbr&val=S78': MEMBER.format(name='Richard H. Stuart', party='R', d=28),
    va.BLOB.format(code='20251', name='BILLS.CSV'): ('Bill_id,Bill_description,Patron_name\n"HB2485","Cannabis control; retail market, penalties.","Krizek"\n'
                                                      '"HB1","School buses; safety.","Doe"\n'),
    va.BLOB.format(code='20251', name='HISTORY.CSV'): ('Bill_id,History_date,History_description,History_refid\n'
                                                        '"HB2485","1/10/2025","H Referred to Committee on General Laws","                    "\n'
                                                        '"HB2485","1/28/2025","H Reported from General Laws with substitute (12-Y 10-N)","H11V2511009        "\n'
                                                        '"HB2485","2/4/2025","H VOTE: Passage (55-Y 45-N)","HV0567              "\n'
                                                        '"HB1","2/4/2025","H VOTE: Passage (100-Y 0-N)","HV0568              "\n'),
    va.BLOB.format(code='20251', name='VOTE.CSV'): ('"H11V2511009","H0353","Y","H0253","N"\n'
                                                     '"HV0567","H0353","Y","H0253","N","H0311","X","H0000","Y"\n'
                                                     '"HV0568","H0353","Y"\n'),
    va.BLOB.format(code='20251', name='Members.csv'): ('"MBR_HOU","MBR_MBRNO","MBR_NAME"\n"H","H0353","Bonita G. Anthony             "\n'
                                                        '"H","H0311","Alex Q. Askew                 "\n"H","H0253","Terry L. Austin               "\n'),
}


class FakeFetcher:
    def __init__(self, delay=1.0):
        self.log, self.asked = [], []

    def text(self, url, **kw):
        self.asked.append(url)
        if url not in PAGES:
            raise OSError(f'404 {url}')
        self.log.append({'url': url, 'read_on': '2026-12-13'})
        return PAGES[url]


class VirginiaVotes(unittest.TestCase):
    def setUp(self):
        self._fetcher = va.VAFetcher
        va.VAFetcher = FakeFetcher

    def tearDown(self):
        va.VAFetcher = self._fetcher

    def test_parsers(self):
        rows, more = va.parse_list(LIST)
        self.assertEqual(rows, [('HB1814', 'Garnishment of wages; protected portion of disposable earnings.'),
                                ('SB1406', 'Marijuana; legalization of simple possession, penalties.')])
        self.assertEqual(more, 'SB1406')
        caption, votes, comms = va.parse_bill_page(BILL)
        self.assertEqual(caption, 'Marijuana; legalization of simple possession, penalties.')
        self.assertEqual([v['code'] for v in votes], ['S09V0017', 'SV0293SB1406', 'SV0370SB1406'])
        self.assertEqual(comms, ['H11', 'S09'])
        self.assertEqual(va.split_names('Adams, D.M., Aird, Cole, J.G., Madam Speaker'), ['Adams, D.M.', 'Aird', 'Cole, J.G.', 'Madam Speaker'])
        floor = va.parse_vote_page(FLOOR_VOTE)
        self.assertEqual(floor['tally'], {'yeas': 3, 'nays': 1, 'rule 36': 0, 'not voting': 1})
        self.assertEqual(floor['members'][-1], ('Stuart', 'Not voting'))
        self.assertEqual(va.committee_of('Reported from General Laws with substitute (12-Y 10-N)', 'H11V25'), 'General Laws')
        self.assertEqual(va.parse_member_page(MEMBER.format(name='Mamie E. Locke', party='D', d=2))['district'], 'Senate District 2')

    def test_record(self):
        rec = va.run(today=va.date(2026, 12, 13))
        self.assertEqual(sorted(b['bill_number'] for b in rec['bills']), ['HB2485', 'SB1406'])
        rolls = {r['state_link']: r for r in rec['roll_calls']}
        floor = rolls[f'{L}?ses=211&typ=vot&val=SV0370SB1406']
        self.assertTrue(floor['is_passage'])
        self.assertEqual((floor['yea'], floor['nay'], floor['nv']), (3, 1, 1))
        comm = rolls[f'{L}?ses=211&typ=vot&val=S09V0017']
        self.assertFalse(comm['is_passage'])
        self.assertTrue(comm['desc'].startswith('Committee vote (Rehabilitation and Social Services)'))
        locke = rec['people']['VA-S0067']
        self.assertEqual((locke['name'], locke['party'], locke['district']), ('Mamie E. Locke', 'D', 'Senate District 2'))
        self.assertIsNone(rec['people']['VA-S-ebbin']['party'])  # on no committee page read, so left blank
        csv_rolls = [r for r in rec['roll_calls'] if r['session_name'] == '2025 Regular Session']
        self.assertEqual(len(csv_rolls), 2)
        passage = next(r for r in csv_rolls if r['is_passage'])
        self.assertEqual((passage['yea'], passage['nay'], passage['nv']), (1, 1, 1))
        self.assertEqual(passage['state_link'], va.BLOB.format(code='20251', name='VOTE.CSV'))
        self.assertEqual(rec['people']['VA-H0353']['name'], 'Bonita G. Anthony')
        self.assertTrue(all(v['vote_text'] in VOTE_TEXTS for r in rec['roll_calls'] for v in r['votes']))
        bill = next(b for b in rec['bills'] if b['bill_number'] == 'HB2485')
        self.assertEqual(bill['state_link'], 'https://lis.virginia.gov/bill-details/20251/HB2485')

    def test_page(self):
        html = vote_pages.state_body('VA', 'Virginia', va.run(today=va.date(2026, 12, 13)))
        self.assertIn('Mamie E. Locke', html)
        self.assertIn('Marijuana; legalization', html)
        self.assertIn('legacylis.virginia.gov', html)


if __name__ == '__main__':
    unittest.main()
