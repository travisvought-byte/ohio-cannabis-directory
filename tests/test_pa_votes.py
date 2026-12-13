"""Pennsylvania votes from the General Assembly's own pages (pipeline/pa_votes.py), on trimmed real markup of House roll
call 500 of 2023 (read from palegis.us on December 13, 2026), made-up members in the same layout, a made-up bill page and
made-up Bill History Data XML in two plausible layouts."""
import io
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.pa_votes as pa  # noqa: E402
from pipeline import votes_common as vc  # noqa: E402
import vote_pages  # noqa: E402

HEAD = '''<title>House Roll Call Vote Summary #500 | 2023-2024 Regular Session - PA House of Representatives</title>
<div class="h6 mb-1 px-2 py-1 bg-light fw-bold">Vote Date</div>
	<a href="/house/roll-calls?sessYr=2023&sessInd=0&date=2023-07-07">Friday Jul 7, 2023</a> 1:31 PM
</div><div class="col-lg-4 align-content-stretch">
	<div class="h6 mb-1 px-2 py-1 bg-light fw-bold">Bill</div>
	<a href="/legislation/bills/2023/hb859">House Bill 859</a>
		PN 1716
</div><div class="col-lg-4">
	<div class="h6 mb-1 px-2 py-1 bg-light fw-bold">Action</div>
		<div>FINAL PASSAGE</div>
</div></div><div class="row"><div class="col">
	<div class="h6 mb-1 px-2 py-1 bg-light fw-bold">Short Title</div>
	<span id="shortTitle">An Act amending the act of April 17, 2016 (P.L.84, No.16), known as the Medical Marijuana Act.</span>
</div></div>
<span class="portlet-title">Vote Summary</span>
<div id="voteSummary" class="fs-6"><div class="d-flex"><div class="flex-grow-1">Yea</div><div>1</div></div>
<div class="d-flex"><div class="flex-grow-1">Nay</div><div>1</div></div>
<div class="d-flex"><div class="flex-grow-1">No Vote</div><div>1</div></div>
<div class="d-flex"><div class="flex-grow-1">Leave</div><div>0</div></div></div>
<div class="grid grid-H">'''
MEMBER = '''<div class="rc-member d-flex align-items-center">
	<div class="rc-member-display flex-grow-1 d-print-none">
		<div class="text-sm-start"><strong><a href='/house/members/bio/{id}/rep-x' target='_self'>Rep. {name}</a> </strong>
			<div><div><span class="badge bg-party-{party}">{party}</span> House District&nbsp;{district}</div></div></div>
	</div>
	<div class="d-print-none">
		<span class="badge text-bg-{tone}" title="{title}" data-bs-toggle="tooltip"><i class="fa-solid fa-check fa-2x fa-fw" aria-hidden="true"></i></span>
	</div>
	<div class="rc-member-print text-success d-none d-print-block">{print}</div>
</div>'''
ROLL = HEAD + ''.join(MEMBER.format(**m) for m in (
    {'id': 1933, 'name': 'Aerion Abney', 'party': 'D', 'district': 19, 'tone': 'success', 'title': 'Yea', 'print': 'ABNEY'},
    {'id': 1970, 'name': 'Joseph Adams', 'party': 'R', 'district': 139, 'tone': 'danger', 'title': 'Nay', 'print': 'ADAMS'},
    {'id': 1999, 'name': 'Pat Doe Jr.', 'party': 'R', 'district': 4, 'tone': 'secondary-alt', 'title': 'No Vote', 'print': 'DOE'},
)) + '</div><div class="rc-member d-flex justify-content-end align-items-center"><span class="h5 m-0">Speaker :</span></div>'
BILL_PAGE = ('<a href="https://www.palegis.us/house/roll-calls/summary?sessYr=2023&sessInd=0&rcNum=500">500</a>'
             '<a href="https://www.palegis.us/house/roll-calls/bybill?BILLNUM=859&amp;SESSIND=0&amp;BILLTYPE=B&amp;BILLBODY=H&amp;SESSYR=2023">all</a>'
             '<a href="https://www.palegis.us/house/committees/roll-call-votes/vote-list?billnum=859&rollcalldate=06-26-2023&committeecode=64&billtype=b&billbody=h">c</a>'
             '<a href="https://www.palegis.us/house/committees/roll-call-votes/vote-list/vote-summary?committeecode=64&rollcallid=612&sessYr=2023&sessInd=0">c</a>')
COMMITTEE = '''<title>House Housing &amp; Community Development | 2023-2024 Session | Committee Vote Summary RCS#612</title>
<h1>House Committee Vote Summary</h1><h2>Vote Details</h2>
<dl><dt>Committee:</dt><dd>Housing &amp; Community Development</dd></dl><div>Date:</div><div>June 26, 2023</div>
<div>Type of Motion:</div><div>Report Bill As Amended</div>
<div>Maker of Motion:</div><a href='/house/members/bio/1800/rep-joshua-siegel'>Rep. Joshua Siegel</a>
<h2>Member Votes</h2><h3>D Majority Members</h3>
<div><a href='/house/members/bio/1100/rep-p-sturla'>Rep. P. Sturla, Chair</a><div>Yea</div></div>
<div><a href='/house/members/bio/1933/rep-aerion-abney'><img src="x.jpg" alt="Photo"></a>
<a href='/house/members/bio/1933/rep-aerion-abney'>Rep. Aerion Abney</a><div>Nay</div></div>
<h3>R Minority Members</h3><div><a href='/house/members/bio/1970/rep-joseph-adams'>Rep. Joseph Adams</a><div>No Vote</div></div>'''
XML_A = b'''<?xml version="1.0"?><bills><bill><billBody>H</billBody><billType>B</billType><billNumber>859</billNumber>
<shortTitle>An Act amending the Medical Marijuana Act</shortTitle><actions><action>Referred</action></actions></bill>
<bill><billBody>S</billBody><billType>B</billType><billNumber>12</billNumber><shortTitle>An Act concerning bridges</shortTitle></bill></bills>'''
XML_B = b'''<?xml version="1.0"?><History><Bill id="HB 859"><PrinterNumber><ShortTitle>Providing for adult-use cannabis</ShortTitle>
</PrinterNumber></Bill></History>'''


def zipped(blob):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('BillHistory.xml', blob)
    return buf.getvalue()


class FakeFetcher:
    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def text(self, url):
        self.asked.append(url)
        for key, html in self.pages.items():
            if key in url:
                return html
        raise OSError(f'not in test: {url}')


class PennsylvaniaVotes(unittest.TestCase):
    def test_bill_history(self):
        bills, _ = pa.parse_bill_history(zipped(XML_A))
        self.assertEqual(bills, {('H', 'B', 859): 'An Act amending the Medical Marijuana Act', ('S', 'B', 12): 'An Act concerning bridges'})
        bills, _ = pa.parse_bill_history(XML_B)
        self.assertEqual(bills, {('H', 'B', 859): 'Providing for adult-use cannabis'})

    def test_summary(self):
        page = pa.parse_summary(ROLL)
        self.assertEqual((page['date'], page['action'], page['bill']), ('2023-07-07', 'FINAL PASSAGE', ('HB', 859)))
        self.assertEqual(page['tally'], {'yea': 1, 'nay': 1, 'no_vote': 1, 'leave': 0})
        self.assertEqual([m['id'] for m in page['members']], ['1933', '1970', '1999'])
        self.assertEqual(page['members'][1]['party'], 'R')
        self.assertEqual(pa.floor_links(BILL_PAGE), ['https://www.palegis.us/house/roll-calls/summary?sessYr=2023&sessInd=0&rcNum=500'])
        self.assertEqual(len(pa.bybill_links(BILL_PAGE)), 1)
        self.assertEqual(pa.vote_list_dates(BILL_PAGE), {'64': {'2023-06-26'}})

    def test_committee(self):
        page = pa.parse_committee(COMMITTEE)
        self.assertEqual((page['date'], page['committee'], page['action']), ('2023-06-26', 'Housing & Community Development', 'Report Bill As Amended'))
        self.assertEqual([(m['id'], m['name'], m['party'], m['code']) for m in page['members']],
                         [('1100', 'P. Sturla', 'D', 'Yea'), ('1933', 'Aerion Abney', 'D', 'Nay'), ('1970', 'Joseph Adams', 'R', 'No Vote')])

    def record(self):
        f = FakeFetcher({'rcNum=500': ROLL, 'bybill': '', 'vote-summary': COMMITTEE, '/legislation/bills/2023/hb859': BILL_PAGE})
        people, unknown = {}, set()
        rolls = pa.bill_rolls(f, 2023, 0, 'H', 'B', 859, 'An Act amending the Medical Marijuana Act', people, unknown)
        self.assertEqual(unknown, set())
        return vc.build_record('PA', rolls, people, {'name': 'PA', 'url': pa.SITE, 'note': 'test'},
                               {'vote_codes': pa.VOTE_CODES, 'passage': pa.PASSAGE_RULE})

    def test_record(self):
        rec = self.record()
        self.assertEqual(len(rec['roll_calls']), 2)
        rc = next(r for r in rec['roll_calls'] if r['desc'].startswith('Floor'))
        comm = next(r for r in rec['roll_calls'] if r['desc'].startswith('Committee'))
        self.assertFalse(comm['is_passage'])
        self.assertEqual((comm['date'], comm['yea'], comm['nay'], comm['nv']), ('2023-06-26', 1, 1, 1))
        self.assertIn('Housing & Community Development', comm['desc'])
        self.assertTrue(rc['is_passage'])
        self.assertEqual((rc['yea'], rc['nay'], rc['nv']), (1, 1, 1))
        self.assertEqual(rec['bills'][0]['bill_number'], 'HB 859')
        self.assertEqual(rec['bills'][0]['state_link'], 'https://www.palegis.us/legislation/bills/2023/hb859')
        doe = rec['people']['PA-1999']
        self.assertEqual((doe['name'], doe['last_name'], doe['party'], doe['district'], doe['role']), ('Pat Doe Jr.', 'Doe', 'R', '4', 'Rep'))
        self.assertEqual(rec['sessions'][0]['session_name'], '2023-2024 Regular Session')

    def test_page(self):
        html = vote_pages.state_body('PA', 'Pennsylvania', self.record())
        self.assertIn('Aerion Abney', html)
        self.assertIn('palegis.us', html)


if __name__ == '__main__':
    unittest.main()
