"""California votes from the Legislature's own pubinfo tables (pipeline/ca_votes.py), on a tiny made-up archive."""
import io
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ca_votes as ca  # noqa: E402
import vote_pages  # noqa: E402


def line(*vals):
    return '\t'.join('NULL' if v is None else (str(v) if isinstance(v, int) else f'`{v}`') for v in vals) + '\n'


def archive():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('BILL_TBL.dat', line('202520260AB8', '20252026', '0', 'AB', '8', 'AMD', None, None, None, None, 'v2', 'Y', 'x', None,
                                       'CX01', None, 'A', 'Chaptered', None)
                   + line('202520260SB9', '20252026', '0', 'SB', '9', 'INT', None, None, None, None, 'v9', 'Y', 'x', None, None, None, 'S', 'In committee', None))
        z.writestr('BILL_VERSION_TBL.dat', line('v1', '202520260AB8', '99', '2025-01-02', 'Introduced', None, 'Hemp-derived <THC> products', None, None, None, None, None, None, None, 'f.lob', 'Y', 'x', None)
                   + line('v2', '202520260AB8', '95', '2025-06-02', 'Amended', None, 'Cannabis: industrial hemp', None, None, None, None, None, None, None, 'f.lob', 'Y', 'x', None)
                   + line('v9', '202520260SB9', '99', '2025-02-02', 'Introduced', None, 'School finance', None, None, None, None, None, None, None, 'f.lob', 'Y', 'x', None))
        z.writestr('BILL_SUMMARY_VOTE_TBL.dat', line('202520260AB8', 'AFLOOR', '2025-06-03 10:00:00', 1, 77, 60, 10, 9, 'PASS', 'x', None, None, None, None, None)
                   + line('202520260AB8', 'CX01', '2025-04-03 10:00:00', 1, 78, 5, 2, 0, 'PASS', 'x', None, None, None, None, None)
                   + line('202520260SB9', 'SFLOOR', '2025-06-03 10:00:00', 1, 79, 30, 9, 1, 'PASS', 'x', None, None, None, None, None))
        z.writestr('BILL_DETAIL_VOTE_TBL.dat', line('202520260AB8', 'AFLOOR', 'Lee', '2025-06-03 10:00:00', 1, 'AYE', 77, 'x', None, 1, None, None)
                   + line('202520260AB8', 'AFLOOR', 'Kim', '2025-06-03 10:00:00', 1, 'NOE', 77, 'x', None, 2, None, None)
                   + line('202520260SB9', 'SFLOOR', 'Lee', '2025-06-03 10:00:00', 1, 'AYE', 79, 'x', None, 1, None, None))
        z.writestr('BILL_MOTION_TBL.dat', line(77, 'Assembly 3rd Reading AB8 Lee', 'x', None) + line(78, 'Do pass as amended', 'x', None))
        z.writestr('LOCATION_CODE_TBL.dat', line('20252026', 'AFLOOR', 'F', None, 'Asm Floor', 'Assembly Floor', 'Y', 'x', None, None))
        z.writestr('LEGISLATOR_TBL.dat', line('AD07', '20252026', 'Lee', 'A', 'Lee', 'Ann', 'Lee', None, None, None, None, 'DEM', 'Y', 'x', None, 'Y')
                   + line('AD12', '20252026', 'Kim', 'A', 'Kim', 'Bo', 'Kim', None, None, None, None, 'REP', 'Y', 'x', None, 'Y'))
    buf.seek(0)
    return zipfile.ZipFile(buf)


class CaliforniaVotes(unittest.TestCase):
    def setUp(self):
        self.rec = ca.state_record([(2025, 'https://example.test/pubinfo_2025.zip', ca.session(archive(), 2025))])

    def test_record(self):
        rec = self.rec
        self.assertEqual([b['bill_number'] for b in rec['bills']], ['AB 8'])  # school finance left out
        self.assertEqual(rec['bills'][0]['title'], 'Cannabis: industrial hemp')
        self.assertEqual(rec['bills'][0]['topic'], 'hemp')
        floor, committee = rec['roll_calls']
        self.assertTrue(floor['is_passage'])
        self.assertFalse(committee['is_passage'])  # committee votes are other motions
        self.assertEqual((floor['yea'], floor['nay'], floor['nv'], floor['passed']), (60, 10, 9, 1))
        self.assertEqual({v['vote_text'] for v in floor['votes']}, {'Yea', 'Nay'})
        lee = rec['people']['CA-A-Ann-Lee']
        self.assertEqual((lee['party'], lee['district'], lee['role']), ('D', 'Assembly District 7', 'Assemblymember'))
        self.assertIn('billVotesClient.xhtml?bill_id=202520260AB8', floor['state_link'])

    def test_page(self):
        html = vote_pages.state_body('CA', 'California', self.rec)
        self.assertIn('Ann Lee', html)
        self.assertIn('Cannabis: industrial hemp', html)
        self.assertIn('pubinfo database', html)
        self.assertNotIn('<THC>', html)


if __name__ == '__main__':
    unittest.main()
