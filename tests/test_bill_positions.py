"""Bill-position puller and pages: Colorado disclosure rows, Iowa declarations, Form 990 officers, page output."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.bill_positions as bp  # noqa: E402
from pipeline.bill_positions import texas_parse  # noqa: E402
import positions_pages  # noqa: E402

HEAD = ('lobbyistName\tlobbyistLastName\tlobbyistFirstName\tlobbyistFirmName\tlobbyistZip\tprimaryLobbyistID\t'
        'annualLobbyistRegistrationID\tbillNumber\tbillInformation\tclientName\tclientZip\tposition\treportMonth\t'
        'reportDueDate\tfiscalYear\trunDate')


def co_row(bill, info, client, pos, month, firm='Capitol Firm LLC'):
    return '\t'.join(['Lee Lobby', 'Lobby', 'Lee', firm, '80203', '111', '222', bill, info, client, '80202', pos, month,
                      '12/15/2025', '2025-2026', '12/01/2025'])


CO = '\n'.join([HEAD,
                co_row('HB25-1001', 'Regulated Marijuana Hospitality', 'Smart Approaches Group', 'Opposing 01/15/2025 to 05/07/2025', 'January'),
                co_row('HB25-1001', 'Regulated Marijuana Hospitality', 'Smart Approaches Group', 'Opposing 01/15/2025 to 05/07/2025', 'February'),
                co_row('HB25-1001', 'Regulated Marijuana Hospitality', 'Dispensary Co, Inc.', 'Supporting 01/15/2025 to 05/07/2025', 'January'),
                co_row('HB25-1003', 'Marijuana Delivery', 'Town Group', 'Amending 01/15/2025 to 02/01/2025, Opposing 02/01/2025 to 05/07/2025', 'March'),
                co_row('SB25-0002', 'School Finance', 'Smart Approaches Group', 'Monitoring 01/15/2025 to Ongoing', 'January')])

IA = ('<table><tr><th>Bill</th><th>LSB Number</th><th>Lobbyist</th><th>Declaration</th><th>Client</th><th>Date</th><th>Comments</th></tr>'
      '<tr><td><a href="/x">HF 100</a></td><td>1234XX</td><td><a href="/l">Pat Doe</a></td><td>Against</td>'
      '<td>Iowa Group &amp; Friends</td><td>02/01/2025 09:00 AM</td><td></td></tr></table>')

XML = b'''<?xml version="1.0"?><Return xmlns="http://www.irs.gov/efile"><ReturnHeader><ReturnTypeCd>990</ReturnTypeCd>
<TaxYr>2024</TaxYr></ReturnHeader><ReturnData><IRS990><Form990PartVIISectionAGrp><PersonNm>Jane Q Chair</PersonNm>
<TitleTxt>PRESIDENT</TitleTxt><IndividualTrusteeOrDirectorInd>X</IndividualTrusteeOrDirectorInd><OfficerInd>X</OfficerInd>
</Form990PartVIISectionAGrp></IRS990></ReturnData></Return>'''


class Puller(unittest.TestCase):
    def test_colorado_groups_and_filters(self):
        rows = bp.colorado_record([(CO, 'https://example.test/co.txt')])
        self.assertEqual(len(rows), 4)  # two monthly rows merge; a change of position splits; school finance is not cannabis
        self.assertEqual(sorted(r['position'] for r in rows if r['organization'] == 'Town Group'), ['Amend', 'Oppose'])
        opp = [r for r in rows if r['position'] == 'Oppose'][0]
        self.assertEqual(opp['report_months'], ['January 2025-2026', 'February 2025-2026'])
        self.assertEqual(opp['position_dates'], '01/15/2025 to 05/07/2025')
        self.assertEqual(opp['lobbyists'][0]['registration_id'], '222')  # every source field kept
        self.assertEqual(bp.norm_name('Dispensary Co, Inc.'), 'dispensary')

    def test_iowa(self):
        rows = bp.iowa_parse(IA, 'https://example.test/ia', {'bill_number': 'HF 100', 'title': 'Medical cannabidiol', 'topic': 'medical'})
        self.assertEqual(rows[0]['position'], 'Oppose')
        self.assertEqual(rows[0]['organization'], 'Iowa Group & Friends')
        self.assertEqual(rows[0]['lsb_number'], '1234XX')

    def test_texas(self):
        page = ('<html><body><p>WITNESS LIST</p><p>Senate Committee Report State Affairs July 21, 2017 - 9:00 AM</p>'
                '<p>FOR:</p><p>Cannon,</p><p>Tina Sr. Director of Gov. Affairs (Austin Chamber), Austin, TX</p>'
                '<p>AGAINST:</p><p>Ayala,</p><p>Caryl (Self), Austin, TX</p>'
                '<p>Doe, Jan (Texans for Safe Kids (TSK)), Dallas, TX</p>'
                '<p>Registering, but not testifying:</p><p>ON:</p><p>Roe, Ray  Analyst (Comptroller of Public Accounts), Austin, TX</p></body></html>')
        rows = texas_parse(page, 'https://example.test/tx', {'bill_number': 'SB 3', 'title': 'Hemp-derived THC products'})
        self.assertEqual([(r['organization'], r['position'], r['appearance']) for r in rows],
                         [('Austin Chamber', 'Support', 'Testifying'), ('Texans for Safe Kids (TSK)', 'Oppose', 'Testifying'),
                          ('Comptroller of Public Accounts', 'On (neither for nor against)', 'Registering, not testifying')])
        self.assertEqual(rows[0]['committee'], 'Senate State Affairs')
        self.assertEqual(rows[0]['position_dates'], 'July 21, 2017')
        self.assertEqual(bp.tx_session('89th Legislature 2nd Special Session'), '892')
        self.assertEqual(bp.tx_session('89th Legislature Regular Session'), '89R')

    def test_match_name(self):
        self.assertEqual(bp.match_name('COLO MINING ASSN'), bp.match_name('Colorado Mining Association'))
        self.assertEqual(bp.match_name('Colorado Psychiatric Society (CPS)'), bp.match_name('Colorado Psychiatric Society'))
        self.assertEqual(bp.match_name('Dylan Consulting dba Good Chemistry'), 'dylan consulting')
        self.assertNotEqual(bp.match_name('Colorado Counties'), bp.match_name('Colorado Municipal League'))

    def test_ohio_boards(self):
        import json, tempfile
        import on_the_record as otr
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'b.json'
            f.write_text(json.dumps({'boards': {'833732401': {'form': '990', 'tax_year': '2025', 'object_id': '1', 'read_on': '2026-12-12',
                         'source': 'https://apps.irs.gov/x.zip', 'people': [{'name': 'JANE <DOE>', 'title': 'CHAIR', 'roles': ['officer']}]}}}))
            old, otr.BOARDS = otr.BOARDS, f
            try:
                html_out = otr.board_block({'ein': '83-3732401'})
            finally:
                otr.BOARDS = old
        self.assertIn('1 listed', html_out)
        self.assertIn('Jane &lt;doe&gt;, Chair', html_out)
        self.assertIn('(officer)', html_out)
        self.assertEqual(otr.board_block({'ein': '00-0000000'}), '')

    def test_990(self):
        got = bp.officers_from_990(XML)
        self.assertEqual(got['form'], '990')
        self.assertEqual(got['people'], [{'name': 'Jane Q Chair', 'title': 'PRESIDENT', 'roles': ['director or trustee', 'officer']}])


class Pages(unittest.TestCase):
    def test_pages(self):
        positions = bp.colorado_record([(CO, 'https://example.test/co.txt')])
        rec = {'state': 'CO', 'checked_on': '2026-12-12', 'positions': positions,
               'organizations': {'smart approaches group': {'searched': 'Smart Approaches Group', 'state': 'CO', 'ein': '123456789',
                                                            'form': '990', 'tax_year': '2024', 'source': 'https://example.test/x.xml',
                                                            'profile': 'https://example.test/p', 'read_on': '2026-12-12',
                                                            'people': [{'name': 'Jane <Q> Chair', 'title': 'PRESIDENT'}]}},
               'sources_read': [{'url': 'https://example.test/co.txt', 'read_on': '2026-12-12', 'result': 'read'}]}
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'CO.json').write_text(json.dumps(rec))
            old = positions_pages.DATA
            positions_pages.DATA = Path(d)
            positions_pages.load.cache_clear()
            try:
                out = positions_pages.pages()
                link = positions_pages.state_link('CO', 'Colorado')
            finally:
                positions_pages.DATA = old
                positions_pages.load.cache_clear()
        self.assertEqual(sorted(out), ['cannabis-positions.html', 'colorado-cannabis-positions.html'])
        page = out['colorado-cannabis-positions.html']
        self.assertIn('Who took a position on Colorado cannabis bills', page)
        self.assertIn('Jane &lt;Q&gt; Chair', page)
        self.assertNotIn('Jane <Q> Chair', page)
        self.assertIn('<caption>Positions filed on Colorado cannabis bills</caption>', page)
        self.assertIn('Oppose 1', page)
        self.assertIn('analytics.js', page)
        self.assertNotIn('School Finance', page)
        self.assertIn('colorado-cannabis-positions.html', link)


class TestTexasSessionNames(unittest.TestCase):
    def test_journal_session_names(self):
        self.assertEqual(bp.tx_session('2025 Regular Session'), '89R')
        self.assertEqual(bp.tx_session('2025 2nd Called Session'), '892')
        self.assertEqual(bp.tx_session('2019 Regular Session'), '86R')
        self.assertIsNone(bp.tx_session('2024 Regular Session'))


if __name__ == '__main__':
    unittest.main()
