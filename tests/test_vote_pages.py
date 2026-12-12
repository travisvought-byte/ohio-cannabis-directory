"""Cannabis votes for every state (December 12, 2026): the LegiScan reader and the pages it feeds."""
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from pipeline import legiscan_votes as lv  # noqa: E402
import vote_pages  # noqa: E402


def fake_zip():
    """A session zip laid out the way LegiScan's datasets are: STATE/session/{bill,people,vote}/*.json."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        def put(path, doc):
            z.writestr('PA/2025-2026_Regular_Session/' + path, json.dumps(doc))
        put('bill/SB1.json', {'bill': {
            'bill_id': 11, 'session_id': 7, 'bill_number': 'SB 1', 'title': 'Adult-use cannabis; regulation and taxation',
            'description': 'Legalizes adult-use cannabis.', 'status': 2, 'status_date': '2026-03-02',
            'url': 'https://legiscan.com/PA/bill/SB1/2025', 'state_link': 'https://www.palegis.us/legislation/bills/2025/sb1',
            'subjects': [], 'sponsors': [{'people_id': 1, 'name': 'Ann Ash', 'sponsor_type_id': 1}],
            'votes': [{'roll_call_id': 101, 'date': '2026-03-02', 'desc': 'Third Reading and Final Passage', 'yea': 1, 'nay': 1,
                       'nv': 0, 'absent': 0, 'total': 2, 'passed': 1, 'chamber': 'S',
                       'state_link': 'https://www.palegis.us/senate/roll-calls/101', 'url': 'https://legiscan.com/PA/rollcall/SB1/id/101'},
                      {'roll_call_id': 102, 'date': '2026-03-01', 'desc': 'Amendment A00012', 'yea': 2, 'nay': 0, 'nv': 0,
                       'absent': 0, 'total': 2, 'passed': 1, 'chamber': 'S'}]}})
        put('bill/SB2.json', {'bill': {'bill_id': 12, 'session_id': 7, 'bill_number': 'SB 2', 'title': 'Highway naming',
                                       'description': 'Names a bridge.', 'votes': [], 'sponsors': [], 'subjects': []}})
        put('people/1.json', {'person': {'people_id': 1, 'name': 'Ann Ash', 'last_name': 'Ash', 'party': 'D', 'role': 'Sen',
                                         'district': 'SD-004', 'votesmart_id': 5}})
        put('people/2.json', {'person': {'people_id': 2, 'name': 'Bo <Birch>', 'last_name': 'Birch', 'party': 'R', 'role': 'Sen',
                                         'district': 'SD-019'}})
        put('vote/101.json', {'roll_call': {'roll_call_id': 101, 'bill_id': 11, 'date': '2026-03-02', 'desc': 'Third Reading and Final Passage',
                                            'votes': [{'people_id': 1, 'vote_id': 1, 'vote_text': 'Yea'},
                                                      {'people_id': 2, 'vote_id': 2, 'vote_text': 'Nay'}]}})
        put('vote/102.json', {'roll_call': {'roll_call_id': 102, 'bill_id': 11, 'date': '2026-03-01', 'desc': 'Amendment A00012',
                                            'votes': [{'people_id': 1, 'vote_id': 1, 'vote_text': 'Yea'},
                                                      {'people_id': 2, 'vote_id': 1, 'vote_text': 'Yea'}]}})
    buf.seek(0)
    return zipfile.ZipFile(buf)


ENTRY = {'session_id': 7, 'session_name': '2025-2026 Regular Session', 'year_start': 2025, 'year_end': 2026, 'special': 0,
         'dataset_hash': 'abc', 'dataset_date': '2026-12-10'}


class VotesTest(unittest.TestCase):
    def setUp(self):
        self.rec = lv.state_record('PA', [(ENTRY, lv.read_session(fake_zip()))])

    def test_reader_keeps_cannabis_bills_and_every_field(self):
        self.assertEqual([b['bill_number'] for b in self.rec['bills']], ['SB 1'])
        self.assertEqual(self.rec['bills'][0]['topic'], 'adult-use')
        self.assertEqual(self.rec['people']['1']['votesmart_id'], 5)  # every field the source gives is kept
        rc = {r['roll_call_id']: r for r in self.rec['roll_calls']}
        self.assertTrue(rc[101]['is_passage'])
        self.assertFalse(rc[102]['is_passage'])
        self.assertEqual(rc[101]['state_link'], 'https://www.palegis.us/senate/roll-calls/101')
        self.assertEqual(self.rec['sessions'][0]['cannabis_bills'], 1)

    def test_no_key_changes_nothing(self):
        import os
        old = os.environ.pop('LEGISCAN_API_KEY', None)
        try:
            self.assertEqual(lv.run(['PA']), 0)
        finally:
            if old is not None:
                os.environ['LEGISCAN_API_KEY'] = old

    def test_pages(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'PA.json').write_text(json.dumps(self.rec))
            old = vote_pages.DATA
            vote_pages.DATA = Path(d)
            vote_pages.load.cache_clear()
            try:
                out = vote_pages.pages()
                link = vote_pages.state_link('PA', 'Pennsylvania')
            finally:
                vote_pages.DATA = old
                vote_pages.load.cache_clear()
        self.assertEqual(sorted(out), ['cannabis-votes.html', 'pennsylvania-cannabis-votes.html'])
        page = out['pennsylvania-cannabis-votes.html']
        self.assertIn('How Pennsylvania lawmakers voted on cannabis', page)
        self.assertIn('https://www.palegis.us/senate/roll-calls/101', page)
        self.assertIn('Bo &lt;Birch&gt;', page)  # escaped
        self.assertNotIn('Bo <Birch>', page)
        self.assertIn('<caption>Pennsylvania lawmakers and their cannabis votes</caption>', page)
        self.assertIn('1 yes · 0 no · 0 other', page)  # Ann Ash: passage vote only, the amendment is not counted
        self.assertIn('Senator, Democrat, Senate District 4', page)
        self.assertIn('analytics.js', page)  # visit counter
        self.assertNotIn('Highway naming', page)
        self.assertIn('pennsylvania-cannabis-votes.html', link)


if __name__ == '__main__':
    unittest.main()
