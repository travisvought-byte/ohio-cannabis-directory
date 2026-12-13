"""Rhode Island votes from votes.rilegislature.gov (pipeline/ri_votes.py). The day-page cards and report rows are trimmed
from real pages (Senate, May 24, 2022: 2022-S 2430, reports 14699 and 14700); the recused vote is made up in the same
layout."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.ri_votes as ri  # noqa: E402
import vote_pages  # noqa: E402


def card(item, caption, report, yeas, nays, nv):
    return f'''
		<div class="col-lg-4 col-md-6 col-12 d-flex p-2">
			<div class="card text-center w-100" style="border-color:black;">
				<div class="card-header bg-gradient fw-bold" style="background-color: #cddfea">
					&nbsp;CALENDAR&nbsp;<br />&nbsp;ITEM&nbsp;{item}&nbsp;
				</div>
				<div class="card-body">
					<div class="card-title" style="font-size:10pt">
							{caption}
					</div>
					<div class="card-title" style="font-size:9pt">
						&nbsp;Senate&nbsp;committee&nbsp;on&nbsp;JUDICIARY&nbsp;<br/>
						<b>&nbsp;Sponsor:&nbsp;Senator&nbsp;Miller&nbsp;</b>
					</div>
					<div class="card-text">
							<a class="text-decoration-underline" href="/Votes/Senate/Report/{report}">Details</a>
					</div>
				</div>
				<div class="card-footer" style="background-color:gainsboro">
					<span style="margin-left: 4px; margin-right:4px;">YEAS-{yeas}</span>
					<span style="margin-left: 4px; margin-right:4px;">NAYS-{nays}</span>
					<span style="margin-left: 4px; margin-right:4px;">NOT VOTING-{nv}</span>
						<span style="margin-left: 4px; margin-right:4px;">RECUSED-0</span>
				</div>
			</div>
		</div>'''


CANNABIS_CAPTION = '&nbsp;RELATING&nbsp;TO&nbsp;FOOD&nbsp;AND&nbsp;DRUGS&nbsp;--&nbsp;<br />&nbsp;THE&nbsp;RHODE&nbsp;ISLAND&nbsp;CANNABIS&nbsp;ACT&nbsp;<br />'
DAY = ('<div class="row">' +
       card('8&nbsp;&nbsp;&nbsp;2022-S&nbsp;2430&nbsp;SUB&nbsp;A', CANNABIS_CAPTION + '&nbsp;Passage&nbsp;<br />&nbsp;Approval&nbsp;of&nbsp;Amendment&nbsp;<br />&nbsp;&nbsp;',
            14699, 37, 0, 1) +
       card('8&nbsp;&nbsp;&nbsp;2022-S&nbsp;2430&nbsp;SUB&nbsp;A', CANNABIS_CAPTION + '&nbsp;&nbsp;<br />&nbsp;Passage&nbsp;as&nbsp;Amended&nbsp;<br />&nbsp;&nbsp;',
            14700, 2, 1, 0) +
       card('9&nbsp;&nbsp;&nbsp;2022-S&nbsp;2397&nbsp;', '&nbsp;RELATING&nbsp;TO&nbsp;CRIMINAL&nbsp;OFFENSES&nbsp;--&nbsp;<br />&nbsp;CHILDREN&nbsp;<br />&nbsp;Passage&nbsp;',
            14701, 38, 0, 0) + '</div>')


def report(rows):
    body = ''.join(f'''
						<br />
						<span style="width: 40px; display: inline-block;">{code}</span>
						<span>&nbsp;&nbsp;{name}</span>''' for code, name in rows)
    return f'''<td style="text-align: left;"><div align="left">
					SEQUENCE NO. 235
				</div></td><td style="text-align: right; vertical-align: top;">TUESDAY, MAY 24, 2022<br />5:09:41 PM</td>
	<table style="width: 100%;"><tr><td style="text-align: left; width: 33%">{body}</td></tr></table>'''


REPORT = report([('Y', 'Acosta'), ('N', 'de la Cruz'), ('R', 'Coyne'), ('Y', 'Mr. President')])
YEAR = ('<td><a href="/Votes/Senate/Session/20220524">24th</a></td><td><a href="/Votes/Senate/Session/20220106">6th</a></td>'
        '<td><a href="/Votes/House/Session/20220524">24th</a></td>')


class RhodeIslandVotes(unittest.TestCase):
    def test_days(self):
        self.assertEqual(ri.day_links(YEAR, 'S'), [('20220106', 'https://votes.rilegislature.gov/Votes/Senate/Session/20220106'),
                                                   ('20220524', 'https://votes.rilegislature.gov/Votes/Senate/Session/20220524')])

    def test_day(self):
        cards = ri.parse_day(DAY)
        self.assertEqual(len(cards), 3)
        c = cards[0]
        self.assertEqual((c['bill_year'], c['chamber_of_bill'], c['number'], c['version']), (2022, 'S', '2430', 'SUB A'))
        self.assertEqual(c['title'], 'RELATING TO FOOD AND DRUGS -- THE RHODE ISLAND CANNABIS ACT')
        self.assertEqual(c['motion'], 'Passage / Approval of Amendment')
        self.assertEqual(cards[1]['motion'], 'Passage as Amended')
        self.assertEqual(c['report_url'], 'https://votes.rilegislature.gov/Votes/Senate/Report/14699')
        self.assertEqual(c['tally'], {'yeas': 37, 'nays': 0, 'not_voting': 1, 'recused': 0})
        self.assertFalse(ri.vc.CANNABIS.search(cards[2]['title']))

    def test_report(self):
        r = ri.parse_report(REPORT)
        self.assertEqual(r['sequence'], 235)
        self.assertEqual(r['votes'][1], ('N', 'de la Cruz'))

    def record(self):
        cards = ri.parse_day(DAY)
        rolls, people, unknown = [], {}, []
        for c in cards[:2]:
            rc, ppl = ri.roll_from('S', '20220524', c, ri.parse_report(REPORT), unknown)
            rolls.append(rc)
            people.update(ppl)
        return ri.record(rolls, people, {'S': [], 'H': []}, [])

    def test_record(self):
        rec = self.record()
        self.assertEqual([b['bill_number'] for b in rec['bills']], ['S 2430'])
        self.assertEqual(rec['bills'][0]['state_link'], 'https://webserver.rilegislature.gov/BillText/BillText22/SenateText22/S2430.pdf')
        self.assertEqual(rec['bills'][0]['session_name'], '2022 January Session')
        rcs = {r['source_file']: r for r in rec['roll_calls']}
        amend = rcs['https://votes.rilegislature.gov/Votes/Senate/Report/14699']
        final = rcs['https://votes.rilegislature.gov/Votes/Senate/Report/14700']
        self.assertFalse(amend['is_passage'])
        self.assertTrue(final['is_passage'])
        self.assertEqual([v['vote_text'] for v in final['votes']], ['Yea', 'Nay', 'Abstain', 'Yea'])
        self.assertEqual((final['yea'], final['nay'], final['abstain']), (2, 1, 1))
        self.assertIn('RI-S-mr-president-2022', rec['people'])
        self.assertIsNone(rec['people']['RI-S-acosta']['party'])
        self.assertEqual(rec['people']['RI-S-de-la-cruz']['name'], 'de la Cruz')

    def test_reuse(self):
        rec = self.record()
        path = ROOT / 'tests' / '_ri_tmp.json'
        try:
            path.write_text(json.dumps(rec), encoding='utf-8')
            rolls, people, complete = ri.previous(path)
        finally:
            path.unlink()
        again = ri.record(list(rolls.values()), people, complete, [])
        self.assertEqual({r['roll_call_id'] for r in again['roll_calls']}, {r['roll_call_id'] for r in rec['roll_calls']})
        self.assertEqual(again['people']['RI-S-mr-president-2022']['note'], rec['people']['RI-S-mr-president-2022']['note'])

    def test_run(self):
        """A whole run on stub pages for one year; the year is marked complete once every day page was read."""
        pages = {ri.YEAR_PAGE.format(chamber='Senate', year=2022): YEAR, ri.YEAR_PAGE.format(chamber='House', year=2022): '',
                 'https://votes.rilegislature.gov/Votes/Senate/Session/20220524': DAY,
                 'https://votes.rilegislature.gov/Votes/Senate/Session/20220106': '<p>no votes</p>',
                 'https://votes.rilegislature.gov/Votes/Senate/Report/14699': REPORT,
                 'https://votes.rilegislature.gov/Votes/Senate/Report/14700': REPORT}

        class Stub:
            def __init__(self, delay=0, timeout=0):
                self.log = []

            def text(self, url, **kw):
                if url not in pages:
                    raise OSError('not in stub')
                return pages[url]

        real = ri.vc.Fetcher
        ri.vc.Fetcher = Stub
        try:
            rolls, people, complete, log = ri.run(5, first_year=2022, old=({}, {}, {}))
        finally:
            ri.vc.Fetcher = real
        self.assertEqual(len(rolls), 2)
        self.assertEqual(complete['S'], [2022])
        self.assertEqual(complete['H'], [])
        self.assertTrue(any(e.get('day_pages_read') == 2 for e in log))

    def test_page(self):
        html = vote_pages.state_body('RI', 'Rhode Island', self.record())
        self.assertIn('CANNABIS ACT', html)
        self.assertIn('votes.rilegislature.gov', html)
        self.assertIn('Acosta', html)


if __name__ == '__main__':
    unittest.main()
