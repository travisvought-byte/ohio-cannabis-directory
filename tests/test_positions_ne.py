"""Nebraska committee statements and online comment lists (pipeline/positions_ne.py), on trimmed real pages read
December 21, 2026. Committee statement fixtures are the pdftotext -layout text of the Legislature's PDFs."""
import unittest
from pathlib import Path

from pipeline import positions_ne as ne

FX = Path(__file__).resolve().parent / 'fixtures/positions/ne'
LB677 = {'bill_number': 'LB677', 'title': 'Change provisions of the Nebraska Medical Cannabis Regulation Act and provide '
         'for regulation of medical cannabis', 'session_name': '109th Legislature (2025-2026)', 'topic': 'adult-use',
         'state_link': 'https://nebraskalegislature.gov/bills/view_bill.php?DocumentID=58979'}


def read(name):
    return (FX / name).read_text(encoding='utf-8')


def find(rows, org, appearance=None):
    return [r for r in rows if r['organization'] == org and (appearance is None or r['appearance'] == appearance)]


class StatementTest(unittest.TestCase):
    def test_header(self):
        h = ne.statement_header(read('cs-109-LB677.txt'))
        self.assertEqual(h['hearing_date_iso'], '2025-03-03')
        self.assertEqual(h['committee'], 'General Affairs')
        self.assertEqual(h['introducer'], 'Hansen')
        self.assertTrue(h['one_liner'].endswith('regulation of medical cannabis'))
        self.assertEqual(h['committee_action'], 'Advanced to General File with amendment(s)')

    def test_lb677_positions(self):
        rows = ne.statement_positions(read('cs-109-LB677.txt'), 'https://x/CS/LB677.pdf', LB677)
        orgs = {r['organization'] for r in rows}
        self.assertNotIn('self', {o.lower() for o in orgs})
        self.assertNotIn('Opening Presenter', orgs)
        af = find(rows, 'Apothecary Farms')[0]
        self.assertEqual((af['position'], af['position_as_filed']), ('Support', 'Proponents'))
        self.assertEqual([w['name'] for w in af['witnesses']], ['LeeAnn Folkers', 'Kevin Gallagher'])
        # opponents continue across the page break; the page footer is not a row
        self.assertEqual(find(rows, 'Heartland Family Service')[0]['position'], 'Oppose')
        self.assertFalse(any('Committee Statement' in o or 'General Affairs Committee' == o for o in orgs))
        self.assertEqual(find(rows, 'Nebraska Hemp Company')[0]['position'], 'Neutral')
        self.assertEqual(find(rows, 'Nebraskans for Medical Marijuana')[0]['position'], 'Support')
        self.assertEqual({r['position'] for r in find(rows, 'Nebraskans for Medical Marijuana')}, {'Support', 'Neutral'})
        self.assertEqual(len(rows), 15)
        r = rows[0]
        for k in ('bill', 'bill_title', 'topic', 'session', 'source', 'hearing_date', 'committee', 'position_dates'):
            self.assertIn(k, r)
        self.assertEqual(r['bill'], 'LB677')

    def test_old_format_written_testimony_and_wrapped_names(self):
        rows = ne.statement_positions(read('cs-107-LB474.txt'), 'u', {**LB677, 'bill_number': 'LB474'})
        self.assertEqual(find(rows, 'Nebraska State Patrol', 'Testified at hearing')[0]['position'], 'Oppose')
        self.assertEqual(find(rows, 'Nebraska Pharmacists Association', 'Written testimony')[0]['position'], 'Support')
        self.assertTrue(find(rows, "Lancaster County Sheriff's Office & Nebraska Sheriffs Association", 'Written testimony'))
        self.assertTrue(find(rows, 'Dept. of Health & Human Services Division of Behavioral Health'))
        self.assertEqual(len(find(rows, 'Heartland Family Service')[0]['witnesses']), 2)

    def test_and_self_and_empty_section(self):
        rows = ne.statement_positions(read('cs-109-LB1235.txt'), 'u', {**LB677, 'bill_number': 'LB1235'})
        nmm = find(rows, 'NMM Nebraskans for Medical Marijuana')[0]
        self.assertEqual(nmm['position'], 'Oppose')
        self.assertTrue(find(rows, 'Pirsch Legal Services and Mahamoto Cultivation Company'))
        self.assertFalse([r for r in rows if r['position'] == 'Neutral'])

    def test_split_orgs(self):
        self.assertEqual(ne.split_orgs('Generation V; Grateful Green'), ['Generation V', 'Grateful Green'])
        self.assertEqual(ne.split_orgs('NE Nebraska / self'), ['NE Nebraska'])
        self.assertEqual(ne.split_orgs('NMM Nebraskans for Medical Marijuana, and self'), ['NMM Nebraskans for Medical Marijuana'])
        self.assertEqual(ne.split_orgs('Self'), [])


class CommentsTest(unittest.TestCase):
    def test_comments(self):
        rows = ne.comment_positions(read('comments-LB677.html'), 'https://x/comments', LB677)
        got = {(r['organization'], r['position'], r['position_as_filed']) for r in rows}
        self.assertEqual(got, {('ACLU Nebraska', 'Support', 'Proponent'),
                               ('Nebraska Chamber of Commerce & Industry', 'Support', 'Proponent'),
                               ('Smart Approaches to Marijuana Nebraska (SAM Nebraska)', 'Oppose', 'Opponent'),
                               ('Project Extra Mile', 'Oppose', 'Opponent'),
                               ('Nebraska Medical Association', 'Neutral', 'Neutral')})
        self.assertEqual(rows[0]['appearance'], 'Online public record comment')
        self.assertEqual(rows[0]['commenters'][0]['name'], 'Scout Richters')

    def test_entities_and_grouping(self):
        page = ('<div class="card-header leg-header">\n Opponent  - 2 Comments Submitted </div>'
                '<div class="col-6 border">Karen O&#039;Keefe</div><div class="col-6 border">Marijuana Policy Project<br /></div>'
                '<div class="col-6 border">A B</div><div class="col-6 border">Marijuana Policy Project</div>')
        rows = ne.comment_positions(page, 'u', LB677)
        self.assertEqual(len(rows), 1)
        self.assertEqual([c['name'] for c in rows[0]['commenters']], ["Karen O'Keefe", 'A B'])


class LinksTest(unittest.TestCase):
    def test_bill_links(self):
        links = ne.bill_links(read('bill-LB677.html'), LB677['state_link'])
        self.assertEqual(links['Committee Statement'], 'https://nebraskalegislature.gov/FloorDocs/109/PDF/CS/LB677.pdf')
        self.assertEqual(links['Online Comment List'],
                         'https://nebraskalegislature.gov/bills/view_online_comments.php?DocumentID=58979')
        self.assertIn('Non Testifiers', links)

    def test_newest_first(self):
        self.assertEqual(ne.legislature_number('109th Legislature (2025-2026)'), '109')


class FakeFetcher:
    """Stands in for votes_common.Fetcher: serves fixtures and logs reads."""

    def __init__(self, pages):
        self.pages, self.log = pages, []

    def get(self, url, **kw):
        self.log.append({'url': url, 'read_on': 'today'})
        return self.pages[url]

    def text(self, url, **kw):
        return self.get(url).decode('utf-8')


class RunTest(unittest.TestCase):
    def test_positions_reads_links(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'NE.json'
            p.write_text(json.dumps({'bills': [LB677]}), encoding='utf-8')
            old, ne.VOTES = ne.VOTES, p
            pages = {LB677['state_link']: read('bill-LB677.html').encode(),
                     'https://nebraskalegislature.gov/bills/view_online_comments.php?DocumentID=58979':
                         read('comments-LB677.html').encode(),
                     'https://nebraskalegislature.gov/FloorDocs/109/PDF/CS/LB677.pdf': b'%PDF-not-real'}
            old_pdf, ne.pdf_text = ne.pdf_text, lambda raw: read('cs-109-LB677.txt')
            try:
                rows, attempts = ne.positions(fetcher=FakeFetcher(pages))
            finally:
                ne.VOTES, ne.pdf_text = old, old_pdf
        self.assertEqual(len(rows), 15 + 5)
        self.assertTrue(any('scanned image' in a.get('result', '') for a in attempts))


if __name__ == '__main__':
    unittest.main()
