"""New Mexico votes from the Legislature's bill lists, bill pages and roll call PDFs (pipeline/nm_votes.py). Uses rows
trimmed from the real 2021 Regular votes folder listing, a bill list row and bill page links in the layout the site
serves, and a short made-up roll call laid out like pdftotext's text of a real House roll call (2021 HB 12). No network."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.nm_votes as nm  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record  # noqa: E402

FIX = ROOT / 'tests' / 'fixtures' / 'votes'
DIR_URL = 'https://www.nmlegis.gov/Sessions/21%20Regular/votes/'
PAGE = 'https://www.nmlegis.gov/Legislation/Legislation?chamber=H&legType=B&legNo=12&year=21'
LIST_HTML = '''<select id="from"><option value="69">2026 Regular</option><option value="61">2021 Regular</option>
<option value="62">2021 Special</option><option value="59">2020 1st Special *</option><option value="50">2016 Regular</option></select>
<select id="to"><option value="69">2026 Regular</option></select>
<table><tr><th>Bill ID</th><th>Title</th><th>Sponsor</th><th>Actions</th><th>Session</th></tr>
<tr><td><a href="/Legislation/Legislation?chamber=H&amp;legType=B&amp;legNo=1&amp;year=21">*HB 1</a></td><td>FEED BILL</td>
<td><a href="/Members/x">A Sponsor</a></td><td>[2] PASSED/H (65-0)</td><td>2021 Regular</td></tr>
<tr><td><a href="/Legislation/Legislation?chamber=H&amp;legType=B&amp;legNo=12&amp;year=21">HB 12</a></td>
<td>CANNABIS REGULATION ACT</td><td><a href="/Members/y">B Sponsor</a></td><td>[3] PASSED/H (39-31)</td><td>2021 Regular</td></tr>
</table>'''
BILL_HTML = '''<a href="https://www.nmlegis.gov/Sessions/21%20Regular/bills/house/HB0012.pdf">Introduced</a>
<a href="https://www.nmlegis.gov/Sessions/21%20Regular/votes/HB0012HVOTE.pdf">Final House Vote</a>
<a href="https://www.nmlegis.gov/Sessions/26 Regular/">Downloads- FTP</a>'''


class NewMexicoVotes(unittest.TestCase):
    def roll(self):
        pages = nm.parse_pdf_text((FIX / 'nm_house_rollcall_layout.txt').read_text(encoding='utf-8'))
        self.assertEqual(len(pages), 1)
        rc, problem = pages[0]
        self.assertIsNone(problem)
        return rc

    def test_sessions_and_list(self):
        opts = nm.session_options(LIST_HTML)
        self.assertEqual(opts, [('69', '2026 Regular', 2026), ('61', '2021 Regular', 2021), ('62', '2021 Special', 2021),
                                ('59', '2020 1st Special', 2020)])
        bills = nm.bill_list(LIST_HTML, nm.LIST + '?Session=61')
        self.assertEqual([b[0] for b in bills], ['HB 1', 'HB 12'])
        self.assertEqual(bills[1][1], PAGE)
        self.assertEqual([b[0] for b in bills if nm.CANNABIS.search(b[2])], ['HB 12'])
        self.assertEqual(nm.list_label(LIST_HTML), '2021 Regular')
        self.assertFalse(nm.has_pager(LIST_HTML))

    def test_files(self):
        folder, linked = nm.bill_page_votes(BILL_HTML, PAGE)
        self.assertEqual(folder, '21 Regular')
        self.assertEqual(linked, ['https://www.nmlegis.gov/Sessions/21%20Regular/votes/HB0012HVOTE.pdf'])
        self.assertEqual(nm.norm_url(nm.VOTES_DIR.format(folder=folder)), DIR_URL)
        files = nm.folder_files((FIX / 'nm_votes_dir_2021.html').read_text(encoding='utf-8'), DIR_URL)
        self.assertIn('HB0012HVOTE.PDF', files)
        got = nm.files_for(('HB', 12), files)
        self.assertEqual([c for c, _ in got], ['H', 'S'])
        self.assertTrue(got[1][1].endswith('/HB0012SVOTE2.PDF'))
        self.assertEqual(nm.files_for(('HB', 4), files), [])  # the odd "MOTION ... HB4" file is not a standard roll call

    def test_parse(self):
        rc = self.roll()
        self.assertEqual((rc['date'], rc['rcs'], rc['chamber']), ('2021-02-26', '102', 'H'))
        self.assertEqual(rc['motion'], 'FINAL PASSAGE')
        self.assertTrue(nm.is_passage(rc['motion']))
        self.assertEqual(dict(rc['votes']), {'Alcon': 'Yea', 'Lara': 'Nay', 'Armstrong, D.': 'Nay', 'Martínez, J.': 'Yea',
                                             'Cadena': 'Yea', 'Roybal Caballero': 'Excused'})
        self.assertTrue(all(v in VOTE_TEXTS for _, v in rc['votes']))
        self.assertEqual(rc['tally'], {'yea': 3, 'nay': 2, 'excused': 1, 'absent': 0, 'present': 0})

    def test_bad_totals_skipped(self):
        text = (FIX / 'nm_house_rollcall_layout.txt').read_text(encoding='utf-8').replace('YEAS: 3', 'YEAS: 4')
        rc, problem = nm.parse_page(text)
        self.assertIsNone(rc)
        self.assertIn('printed', problem)
        self.assertEqual(nm.parse_page('a scanned page with no text layer'), (None, 'no column header'))

    def test_helpers(self):
        self.assertEqual(nm.chunks('Cadena X      Lara'), [(0, 'Cadena'), (7, 'X'), (14, 'Lara')])
        self.assertEqual(nm.motion_of(['   F I N A L P A S S A G E   ']), 'FINAL PASSAGE')
        self.assertFalse(nm.is_passage('M O T I O N T O T A B L E'))
        self.assertEqual(nm.bill_code('*HJR 3'), ('HJR', 3))

    def test_page(self):
        rc = self.roll()
        people, votes = {}, []
        for name, v in rc['votes']:
            key, p = nm.person('H', name)
            people.setdefault(key, p)
            votes.append((key, v))
        roll = {'session_name': '2021 Regular Session', 'year_start': 2021, 'year_end': 2021, 'bill': 'HB 12',
                'title': 'CANNABIS REGULATION ACT', 'bill_link': PAGE, 'date': rc['date'], 'chamber': 'H', 'committee': None,
                'motion': rc['motion'], 'source': DIR_URL + 'HB0012HVOTE.PDF', 'seq': rc['rcs'], 'votes': votes,
                'tally': rc['tally'], 'passage': True}
        rec = build_record('NM', [roll], people, source={'name': 'New Mexico Legislature', 'url': nm.LIST, 'note': 'test'},
                           rules={'vote_codes': 'test', 'passage': 'test'})
        self.assertEqual((rec['roll_calls'][0]['yea'], rec['roll_calls'][0]['nay'], rec['roll_calls'][0]['excused']), (3, 2, 1))
        self.assertEqual(rec['people']['NM-H-armstrong-d']['last_name'], 'Armstrong')
        html = vote_pages.state_body('NM', 'New Mexico', rec)
        self.assertIn('CANNABIS REGULATION ACT', html)
        self.assertIn('nmlegis.gov', html)


if __name__ == '__main__':
    unittest.main()
