"""Arkansas votes from arkleg.state.ar.us (pipeline/ar_votes.py). Bill-list rows, the bill page's vote row and the
vote page are trimmed from real pages (2021 Regular Session, HB1525); the member page is made up in the layout the
site serves ("Representative Matthew J. Shepherd (R)", District: 6)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ar_votes as ar  # noqa: E402
import vote_pages  # noqa: E402

Q = '2021%2F2021R'
OPTIONS = ('<select id="ddBienniumSessionViewBills" name="ddBienniumSession"><option value="">-Select One-</option>'
           '<option value="2027/2027R">2027 - Regular Session, 2027</option><option value="2021/2021R">2021 - Regular Session, 2021</option>'
           '<option value="2017/2017R">2017 - Regular Session, 2017</option><option value="2015/2015R">2015 - Regular Session, 2015</option></select>')


def row(bill, title, q=Q):
    return (f'<div class="row tableRow" data-fixed="true" aria-rowindex="2" role="row">\n<div class="col-md-2" aria-colindex="1" role="gridcell">\n'
            f'<div class="measureTitle" style="margin:0px; padding:0px;">\n<a class="d-sm-none d-md-block d-lg-block d-xl-block" aria-label="Bill Number {bill}" '
            f'href="/Bills/Detail?id={bill}&ddBienniumSession={q}">{bill}</a>\n</div>\n'
            f'<div class="d-sm-block d-md-none d-lg-none d-xl-none" aria-hidden="true"><b>Sponsor:</b> <a aria-label="Sponsor:Shepherd" '
            f'href="/Legislators/Detail?member=Shepherd&ddBienniumSession={q}">Shepherd</a></div>\n</div>\n'
            f'<div class="col-md-7" aria-colindex="2" role="gridcell">\n {title}\n</div>\n'
            f'<div class="col-md-2 d-none d-md-block d-lg-block d-xl-block" aria-colindex="3" role="gridcell">\n<a aria-label="Sponsor:Shepherd" '
            f'href="/Legislators/Detail?member=Shepherd&ddBienniumSession={q}">Shepherd</a>\n</div>\n</div>\n')


LIST_2021 = OPTIONS + '<div role="grid">' + row('HB1002', 'TO CLARIFY THE REQUIREMENTS FOR THE PROPERTY TAX EXEMPTION FOR DISABLED VETERANS.') \
    + row('HB1525', 'CONCERNING THE UNLAWFUL POSSESSION, TRANSPORTATION, AND USE OF MEDICAL MARIJUANA.') + '</div>'
LIST_2017 = ('<div role="grid">' + row('HB1001', 'AN ACT FOR THE HOUSE APPROPRIATION.', '2017%2F2017R') + '</div>'
             '<a href="?start=20&type=HB&ddBienniumSession=2017%2F2017R#SearchResults">2</a>'
             '<a href="?start=980&type=HB&ddBienniumSession=2017%2F2017R#SearchResults">50</a>')
SEARCH_2017 = '<div role="grid">' + row('HB1400', 'TO AMEND THE ARKANSAS MEDICAL MARIJUANA AMENDMENT OF 2016.', '2017%2F2017R') \
    + row('HB1072', 'AN ACT FOR THE DEPARTMENT OF FINANCE AND ADMINISTRATION APPROPRIATION.', '2017%2F2017R') + '</div>'

DETAIL = '''<h1 style="font-size:24px; text-transform:uppercase;">HB1525 - CONCERNING THE UNLAWFUL POSSESSION, TRANSPORTATION, AND USE OF MEDICAL MARIJUANA.</h1><br />
<div class="col-md-6" role="grid" id="tableDataWrapper">
<div class="row tableRowAlt" data-fixed="true" aria-rowindex="19" role="row">
 <div class="col-md-2" aria-colindex="1" role="gridcell">
 Senate
 </div>
 <div class="col-md-3" aria-colindex="2" role="gridcell">
 4/8/2021&nbsp;4:55:30 PM
 </div>
 <div class="col-md-5" aria-colindex="3" role="gridcell">
 Received from the House.
 </div>
 <div class="col-md-2" style="text-align:center;" aria-colindex="4" role="gridcell">
 </div>
</div>
<div class="row tableRow" data-fixed="true" aria-rowindex="20" role="row">
 <div class="col-md-2" aria-colindex="1" role="gridcell">
 House
 </div>
 <div class="col-md-3" aria-colindex="2" role="gridcell">
 4/8/2021&nbsp;1:17:37 PM
 </div>
 <div class="col-md-5" aria-colindex="3" role="gridcell">
 Read the third time and passed and ordered transmitted to the Senate.
 </div>
 <div class="col-md-2" style="text-align:center;" aria-colindex="4" role="gridcell">
 <a href="/Bills/Votes?id=HB1525&rcs=2742&chamber=House&ddBienniumSession=2021%2F2021R">House Votes</a>
 </div>
</div></div>'''


def member(param, text, i):
    return (f'<div aria-colindex="{i}" role="gridcell">\n<a href="/Legislators/Detail?member={param}&amp;ddBienniumSession=2021%2F2021R">\n'
            f'{text}\n</a>\n</div>\n')


def block(label, n, members):
    out = f'<br />\n<div class="row">\n<div class="col-md-12">\n<b style="font-size:23px;">{label}: {n}</b>\n</div>\n</div>\n'
    if members:
        out += '<div role="grid"><div class="voteList" role="row" data-fixed="true" aria-rowindex="1">\n' + ''.join(members) + '</div></div>\n'
    return out


VOTE = ('<div class="container"><div class="row"><div class="col-md-10"><h1>House Vote - Thursday, April 8, 2021 1:17:37 PM</h1></div>'
        '<div class="col-md-2"><a href="/Bills/Detail?id=HB1525&ddBienniumSession=2021%2F2021R">&laquo; Back to HB1525</a></div></div>'
        '<div class="row"><div class="col-md-12"><b style="font-size:23px;">HB1525 - CONCERNING THE UNLAWFUL POSSESSION, TRANSPORTATION, '
        'AND USE OF MEDICAL MARIJUANA.</b><br /></div></div>'
        + block('Yeas', 2, [member('Barker', 'Barker', 1), member('Beatty&#x2B;Jr.', 'Beatty Jr.', 2)])
        + block('Nays', 0, [])
        + block('Non Voting', 2, [member('F.&#x2B;Allen', 'F. Allen', 1), member('Shepherd', 'Mr. Speaker', 2)])
        + block('Present', 0, []) + block('Excused', 0, [])
        + '</div><script>fixVoteGridStyling("load");</script><div class="col-md-3" id="subNavColumn">'
          '<a href="/Legislators/Detail?member=Nobody&ddBienniumSession=2021%2F2021R">x</a></div>')


def member_page(title, name, party, district):
    return (f'<div class="row"><div class="col-md-12"><h1>{title} {name} ({party})</h1></div></div>'
            f'<div class="row tableRow"><div class="col-md-4">Phone:</div><div class="col-md-8">501-555-0100</div></div>'
            f'<div class="row tableRow"><div class="col-md-4">District:</div><div class="col-md-8">{district}</div></div>'
            f'<div class="row tableRow"><div class="col-md-4">Seniority:</div><div class="col-md-8">5</div></div>')


B = 'https://www.arkleg.state.ar.us'
MEMBER = B + '/Legislators/Detail?member={}&ddBienniumSession=2021%2F2021R'
PAGES = {
    ar.SESSION_PAGE: LIST_2021,
    ar.LIST.format(t='HB', q=Q, n=0): LIST_2021,
    ar.DETAIL.format(bill='HB1525', q=Q): DETAIL,
    B + '/Bills/Votes?id=HB1525&rcs=2742&chamber=House&ddBienniumSession=2021%2F2021R': VOTE,
    MEMBER.format('Barker'): member_page('Representative', 'Sonia Eubanks Barker', 'D', 7),
    MEMBER.format('Beatty+Jr.'): member_page('Representative', 'Howard M. Beaty, Jr.', 'R', 9),
    MEMBER.format('F.+Allen'): member_page('Representative', 'Fred Allen', 'D', 30),
    MEMBER.format('Shepherd'): member_page('Representative', 'Matthew J. Shepherd', 'R', 6),
    ar.LIST.format(t='HB', q='2017%2F2017R', n=0): LIST_2017,
    ar.SEARCH.format(t='HB', kw='marijuana', q='2017%2F2017R'): SEARCH_2017,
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


class ArkansasVotes(unittest.TestCase):
    def setUp(self):
        self._fetcher = ar.Fetcher
        ar.Fetcher = FakeFetcher

    def tearDown(self):
        ar.Fetcher = self._fetcher

    def test_parsers(self):
        self.assertEqual(ar.parse_sessions(OPTIONS), ['2027/2027R', '2021/2021R', '2017/2017R', '2015/2015R'])
        self.assertEqual(ar.session_info('2021/2022F'), ('2022 Fiscal Session', 2022))
        self.assertEqual(ar.session_info('2023/2024S2'), ('2024 Second Extraordinary Session', 2024))
        self.assertEqual([b for b, _ in ar.parse_bill_rows(LIST_2021)], ['HB1002', 'HB1525'])
        self.assertEqual(ar.max_start(LIST_2017, 'HB'), 980)
        title, votes = ar.parse_detail(DETAIL, B + '/Bills/Detail?id=HB1525&ddBienniumSession=2021%2F2021R')
        self.assertTrue(title.startswith('CONCERNING THE UNLAWFUL'))
        self.assertEqual([(v['chamber'], v['when']) for v in votes], [('H', '4/8/2021 1:17:37 PM')])
        page = ar.parse_vote_page(VOTE, votes[0]['url'])
        self.assertEqual(page['date'], '2021-04-08')
        self.assertEqual([(m[0], m[2]) for m in page['members']],
                         [('Barker', 'Yea'), ('Beatty Jr.', 'Yea'), ('F. Allen', 'Not voting'), ('Shepherd', 'Not voting')])
        self.assertEqual(ar.parse_member(member_page('Senator', 'Bob Ballinger', 'R', 5))['party'], 'R')

    def test_record(self):
        rec = ar.run(today=ar.date(2026, 12, 13))
        self.assertEqual([b['bill_number'] for b in rec['bills']], ['HB1525'])
        rc = rec['roll_calls'][0]
        self.assertEqual((rc['date'], rc['chamber'], rc['yea'], rc['nay'], rc['nv']), ('2021-04-08', 'H', 2, 0, 2))
        self.assertTrue(rc['is_passage'])
        self.assertEqual(rc['printed_tally'], {'yeas': 2, 'nays': 0, 'non voting': 2, 'present': 0, 'excused': 0})
        self.assertIn('rcs=2742', rc['state_link'])
        shep = rec['people']['AR-H-matthew-j-shepherd']
        self.assertEqual((shep['party'], shep['district'], shep['last_name']), ('R', 'House District 6', 'Shepherd'))
        self.assertEqual(rec['people']['AR-H-howard-m-beaty-jr']['member_param'], 'Beatty Jr.')
        self.assertEqual(rec['sessions'][0]['session_name'], '2021 Regular Session')

    def test_keyword_search(self):
        # 2017's list runs to 50 pages, so it is read through the keyword search; the appropriation bill that mentions
        # marijuana in its text is dropped because its title does not
        f = FakeFetcher()
        found = ar.collect_bills(f, '2017/2017R', ar.Deadline(1))
        self.assertEqual(list(found), ['HB1400'])
        self.assertIn(ar.SEARCH.format(t='HB', kw='marijuana', q='2017%2F2017R'), f.asked)
        self.assertNotIn(ar.LIST.format(t='HB', q='2017%2F2017R', n=20), f.asked)

    def test_page(self):
        html = vote_pages.state_body('AR', 'Arkansas', ar.run(today=ar.date(2026, 12, 13)))
        self.assertIn('Matthew J. Shepherd', html)
        self.assertIn('MEDICAL MARIJUANA', html)
        self.assertIn('arkleg.state.ar.us', html)


if __name__ == '__main__':
    unittest.main()
