"""New Jersey votes from the Legislature's own vote files (pipeline/nj_votes.py), on made-up rows."""
import io
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.nj_votes as nj  # noqa: E402
import vote_pages  # noqa: E402

FLOOR = ('"Bill","Full_Name","Session_Date","CurrentStatus","Abstract","Action","Legislator_Vote"\n'
         '"A21    ","Doe Jr., Jane Q.","12/17/2020","APP","Cannabis Regulatory Act","3RDG FINAL PASSAGE","Y"\n'
         '"A21    ","Roe, Rick","12/17/2020","APP","Cannabis Regulatory Act","3RDG FINAL PASSAGE","N"\n'
         '"A21    ","Poe, Pat","12/17/2020","APP","Cannabis Regulatory Act","3RDG FINAL PASSAGE",""\n'
         '"A21    ","Doe Jr., Jane Q.","12/17/2020","APP","Cannabis Regulatory Act","AMEND","Y"\n'
         '"A21    ","Doe Jr., Jane Q.","12/17/2020","APP","Cannabis Regulatory Act","AMEND","N"\n'
         '"A30    ","Roe, Rick","12/17/2020","APP","School buses","3RDG FINAL PASSAGE","Y"\n')
COMMITTEE = ('"Bill_Type","Bill_Number","Abstract","Agenda_Date","Committee_House","Agenda_Type","Agenda_Sequence","BillAction","Name","Party","LegislatorVote"\n'
             '"A","21","Cannabis Regulatory Act","11/9/2020 10:00:00","AJU","M","0","r/favorably","Doe Jr., Jane Q.","D","Yes"\n'
             '"A","21","Cannabis Regulatory Act","11/9/2020 10:00:00","AJU","M","0","r/favorably","Roe, Rick","R","Abstain"\n')


def zipped(name, text):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr(name, text)
    return buf.getvalue()


class NewJerseyVotes(unittest.TestCase):
    def record(self):
        floor = [r for r in nj.read_zip(zipped('A2020.txt', FLOOR)) if nj.CANNABIS.search(r['abstract'])]
        comm = nj.read_zip(zipped('CA2020-2021.txt', COMMITTEE))
        parties = {r['name']: r['party'] for r in comm}
        rolls = nj.floor_rolls(floor, 'A', 2020, 'https://pub.njleg.gov/votes/A2020.zip')
        rolls += nj.committee_rolls(comm, 2020, 'https://pub.njleg.gov/votes/CA2020-2021.zip')
        return nj.state_record(rolls, parties)

    def test_record(self):
        rec = self.record()
        self.assertEqual(rec['state'], 'NJ')
        self.assertEqual([b['bill_number'] for b in rec['bills']], ['A21'])
        bill = rec['bills'][0]
        self.assertEqual(bill['state_link'], 'https://pub.njleg.gov/Bills/2020/A0500/21_I1.HTM')
        self.assertEqual(bill['session_name'], '2020-2021 Legislature')
        self.assertEqual(len(rec['roll_calls']), 4)  # final passage, two amendment votes, one committee vote
        final = next(r for r in rec['roll_calls'] if 'FINAL' in r['desc'])
        self.assertTrue(final['is_passage'])
        self.assertEqual((final['yea'], final['nay'], final['nv']), (1, 1, 1))
        self.assertEqual([v['vote_text'] for v in final['votes']], ['Yea', 'Nay', 'Not voting'])
        amend = [r for r in rec['roll_calls'] if 'AMEND' in r['desc']]
        self.assertEqual(sorted(len(r['votes']) for r in amend), [1, 1])
        self.assertFalse(any(r['is_passage'] for r in amend))
        comm = next(r for r in rec['roll_calls'] if r['desc'].startswith('Committee'))
        self.assertEqual(comm['abstain'], 1)
        doe = rec['people']['NJ-A-doe-jr-jane-q']
        self.assertEqual((doe['name'], doe['party']), ('Jane Q. Doe Jr.', 'D'))
        self.assertIsNone(rec['people']['NJ-A-poe-pat']['party'])

    def test_page(self):
        html = vote_pages.state_body('NJ', 'New Jersey', self.record())
        self.assertIn('Jane Q. Doe Jr.', html)
        self.assertIn('Cannabis Regulatory Act', html)
        self.assertIn('pub.njleg.gov', html)


if __name__ == '__main__':
    unittest.main()
