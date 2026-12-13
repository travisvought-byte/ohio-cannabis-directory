"""Louisiana votes from the Legislature's own bill pages and vote PDFs (pipeline/la_votes.py). The bill page is trimmed
from a real page; the list rows and the vote texts are made up in the same layout."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.fl_votes as fl  # noqa: E402
import pipeline.la_votes as la  # noqa: E402
import vote_pages  # noqa: E402

FIX = ROOT / 'tests' / 'fixtures' / 'votes'
PAGE_URL = 'https://legis.la.gov/legis/BillInfo.aspx?i=236174'


def read(name):
    return (FIX / name).read_text(encoding='utf-8')


class LouisianaVotes(unittest.TestCase):
    def test_sessions(self):
        self.assertEqual(la.session_name('19RS'), '2019 Regular Session')
        self.assertEqual(la.session_name('182ES'), '2018 Second Extraordinary Session')
        self.assertEqual(la.session_year('241ES'), 2024)

    def test_list_and_postback(self):
        html = read('la_list_19RS_HB.html')
        rows = la.parse_list(html)
        self.assertEqual([(r[0], r[1]) for r in rows], [('236618', 'HB2'), ('236174', 'HB358')])
        self.assertEqual([r[1] for r in rows if la.CANNABIS.search(r[2])], ['HB358'])
        target = la.next_postback(html)
        self.assertEqual(target, 'ctl00$ctl00$PageBody$PageContent$DataPager1$ctl02$ctl00')
        fields = la.form_fields(html, target)
        self.assertEqual(fields['__VIEWSTATE'], 'abc123')
        self.assertEqual(fields['__EVENTVALIDATION'], 'ev&1')
        self.assertNotIn('ctl00$Go', fields)  # submit buttons are not sent with a postback
        self.assertEqual(la.form_action(html, 'https://legis.la.gov/legis/BillSearchListQ.aspx?s=19RS&r=HB1*'),
                         'https://legis.la.gov/legis/BillSearchListQ.aspx?s=19RS&r=HB1*')
        self.assertIsNone(la.next_postback('<a disabled="disabled"> &gt; </a>'))

    def test_bill_page(self):
        page = la.parse_bill_page(read('la_bill_19RS_HB358.html'), PAGE_URL)
        self.assertEqual((page['bill_id'], page['bill']), ('HB358', 'HB 358'))
        self.assertEqual(page['title'], 'DRUGS/CONTROLLED: Provides relative to marijuana for therapeutic use')
        self.assertEqual(page['status'], 'Signed by the Governor - Act 284')
        self.assertEqual(page['session'], '2019 Regular Session')
        self.assertEqual(len(page['votes']), 8)  # the Act link is not a vote
        self.assertEqual(page['votes'][-1], ('H', 'FINAL PASSAGE', '289', 'https://legis.la.gov/legis/ViewDocument.aspx?d=1134195'))
        self.assertEqual(page['votes'][0][1], 'CONCUR IN SENATE AMENDMENTS')
        self.assertEqual(page['votes_page'], 'https://legis.la.gov/legis/BillDocs.aspx?i=236174&t=votes')
        passage = [la.is_passage(m) for _, m, _, _ in page['votes']]
        self.assertEqual(passage, [True, True, False, False, False, True, False, True])

    def test_vote_layout(self):
        rc, problem = la.parse_vote(read('la_vote_layout.txt'))
        self.assertIsNone(problem)
        self.assertEqual(rc['date'], '2019-05-14')
        self.assertEqual(rc['tally'], {'yea': 11, 'nay': 3, 'absent': 2})
        votes = dict(rc['votes'])
        self.assertEqual(votes['Brown, C.'], 'Yea')
        self.assertEqual(votes['Morris, Jim'], 'Absent')
        self.assertEqual(votes['Mr. Speaker'], 'Yea')
        rc, problem = la.parse_vote(read('la_vote_layout.txt').replace('Total -- 11', 'Total -- 12'))
        self.assertIsNone(rc)
        self.assertIn('printed 12, read 11', problem)

    def test_vote_plain(self):
        rc, problem = la.parse_vote(read('la_vote_plain.txt'))
        self.assertIsNone(problem)
        self.assertEqual(rc['tally'], {'yea': 3, 'nay': 1, 'absent': 0})

    def record(self):
        page = la.parse_bill_page(read('la_bill_19RS_HB358.html'), PAGE_URL)
        sname = la.session_name('19RS')
        rc, _ = la.parse_vote(read('la_vote_layout.txt'))
        people, vs = {}, []
        for name, vote in rc['votes']:
            key, p = la.person('H', name, sname)
            people.setdefault(key, p)
            vs.append((key, vote))
        ch, motion, seq, url = page['votes'][-1]
        rolls = [{'session_name': sname, 'year_start': 2019, 'year_end': 2019, 'bill': page['bill'], 'title': page['title'],
                  'bill_link': la.BILL_LINK.format(code='19RS', bill=page['bill_id']), 'status': page['status'],
                  'date': rc['date'], 'chamber': ch, 'committee': None, 'motion': motion, 'source': url, 'seq': seq,
                  'votes': vs, 'tally': rc['tally'], 'passage': la.is_passage(motion)}]
        return fl.finish('LA', rolls, people, source={'name': 'Louisiana State Legislature', 'url': la.SITE, 'note': 'test'},
                         rules={'vote_codes': 'x', 'passage': 'y'}, log=[], complete={sname}, carried_dates={})

    def test_record_and_page(self):
        rec = self.record()
        self.assertEqual(rec['bills'][0]['state_link'], 'https://legis.la.gov/legis/BillInfo.aspx?s=19RS&b=HB358')
        r = rec['roll_calls'][0]
        self.assertTrue(r['is_passage'])
        self.assertEqual((r['yea'], r['nay'], r['absent']), (11, 3, 2))
        self.assertEqual(r['printed_tally'], {'yea': 11, 'nay': 3, 'absent': 2})
        self.assertIn('LA-H-brown-c', rec['people'])
        self.assertEqual(rec['people']['LA-H-brown-c']['last_name'], 'Brown')
        self.assertIn('LA-H-presiding-officer-2019-regular-session', rec['people'])
        self.assertIsNone(rec['people']['LA-H-pylant']['party'])
        html = vote_pages.state_body('LA', 'Louisiana', rec)
        self.assertIn('Provides relative to marijuana', html)
        self.assertIn('legis.la.gov', html)


if __name__ == '__main__':
    unittest.main()
