"""Missouri votes (pipeline/mo_votes.py): the House's XML past exports and roll call PDFs, and the Senate's journals.
The session list is a trimmed copy of the real XMLPastExports.html; the bill and representative XML follow the element
names the House documents (XMLBillExports.html, XMLMemberExports.html); the House roll call is a shortened made-up one
in the layout of the real roll call /billtracking/bills171/rollcalls/038.004.pdf; the journal text is a shortened
made-up block in the layout of the real Senate journal of March 10, 2025 (25info/pdf-jrnl/DAY34.pdf). No network."""
import io
import sys
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.mo_votes as mo  # noqa: E402
import vote_pages  # noqa: E402
from pipeline.votes_common import VOTE_TEXTS, build_record  # noqa: E402

PAST = """<ul>
<li><a href="https://documents.house.mo.gov/xml/261.zip">2026 Regular Session</a></li>
<li><a href="https://documents.house.mo.gov/xml/254.zip">2025 2nd Extraordinary Session</a></li>
<li><a href="https://documents.house.mo.gov/xml/171.zip">2017 Regular Session</a></li>
<li><a href="https://documents.house.mo.gov/xml/161.zip">2016 Regular Session</a></li>
</ul>"""

BILL_XML = """<?xml version="1.0" encoding="utf-8"?>
<BillInformation>
  <BillNumber>HB 461</BillNumber>
  <CurrentBillString>HCS HB 461</CurrentBillString>
  <Title><ShortTitle>MEDICAL MARIJUANA</ShortTitle><LongTitle>Establishes the medical marijuana program</LongTitle></Title>
  <LastAction>Third Read and Passed (S)</LastAction>
  <Action><Description>Third Read and Passed (H)</Description><PubDate>2017-03-08T00:00:00</PubDate>
    <RollCall><TotalYes>4</TotalYes><TotalNo>2</TotalNo><TotalPresent>1</TotalPresent></RollCall></Action>
  <Action><Description>Voted Do Pass (S)</Description><PubDate>2017-04-01T00:00:00</PubDate></Action>
  <Action><Description>Third Read and Passed (S)</Description><PubDate>2017-04-10T00:00:00</PubDate></Action>
  <Amendment><AmendmentText>HA 1</AmendmentText>
    <RollCalls><RollCall><RollCallPDF>https://documents.house.mo.gov/billtracking/bills171/rollcalls/038.003.pdf</RollCallPDF>
    <SessionDay>38</SessionDay><RollCallNumber>3</RollCallNumber><TotalYes>4</TotalYes></RollCall></RollCalls></Amendment>
  <BillText><BillTextLink>x</BillTextLink>
    <RollCalls><RollCall><RollCallPDF>billtracking/bills171/rollcalls/038.004.pdf</RollCallPDF>
    <SessionDay>38</SessionDay><RollCallNumber>4</RollCallNumber><TotalYes>4</TotalYes><TotalNo>2</TotalNo>
    <TotalPresent>1</TotalPresent></RollCall></RollCalls></BillText>
</BillInformation>"""
OTHER_XML = """<BillInformation><BillNumber>HB 2</BillNumber><Title><LongTitle>Modifies school calendars</LongTitle></Title>
</BillInformation>"""
MEMBER_XML = """<RepresentativeData><RepresentativeInfo><LastName>Adams</LastName><FirstName>Joe</FirstName>
<DistrictNum>86</DistrictNum><Party>Democrat</Party></RepresentativeInfo></RepresentativeData>"""
MEMBER2_XML = """<RepresentativeData><RepresentativeInfo><LastName>Fitzwater</LastName><FirstName>Travis</FirstName>
<DistrictNum>49</DistrictNum><Party>Republican</Party></RepresentativeInfo></RepresentativeData>"""
MEMBER3_XML = """<RepresentativeData><RepresentativeInfo><LastName>Fitzwater</LastName><FirstName>Paul</FirstName>
<DistrictNum>144</DistrictNum><Party>Republican</Party></RepresentativeInfo></RepresentativeData>"""

ROLL = """                         State of Missouri - House of Representatives
                                   FIRST REGULAR SESSION
                                   99th General Assembly
Session Day 38                                                              Roll Call 4
HB 461                                                                Date   3/8/2017
HBs FOR THIRD READING :
MEDICAL MARIJUANA
@ - ADAMS           Y - DOGAN            Y - KORMAN          Y - REDMON
Y - ALFERMAN        Y - FITZWATER 144    N - LANT            P - VAN SCHOIACK
N - ANDERS
Total Yes : 5
Total No : 2
Total Present : 1
Total Absent : 1
Vacancies : 1
"""

JOURNAL = """Journal of the Senate
FIRST REGULAR SESSION
THIRTY-FOURTH DAY - MONDAY, APRIL 10, 2017
On motion of Senator Rowden, SCS for HCS for HB 461 was read the 3rd time and passed by the following vote:
YEAS—Senators
Brown (16)    Chappelle-Nadal    Emery    O'Laughlin
Rowden
4 Journal of the Senate
Schupp—6
NAYS—Senators
Onder    Brown (26)—2
Absent—Senators—None
Absent with leave—Senators
Wallingford—1
Vacancies—None
The President declared the bill passed.
Senator Onder moved that SA 1 to SB 9 be adopted, which motion prevailed by the following vote:
YEAS—Senators
Onder—1
NAYS—Senators—None
Absent—Senators—None
Absent with leave—Senators—None
Vacancies—None
"""


def zip_bytes():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('171/HB461.xml', BILL_XML)
        z.writestr('171/HB2.xml', OTHER_XML)
        z.writestr('171/reps/R1.xml', MEMBER_XML)
        z.writestr('171/reps/R2.xml', MEMBER2_XML)
        z.writestr('171/reps/R3.xml', MEMBER3_XML)
    return buf.getvalue()


class TestHouse(unittest.TestCase):
    def test_sessions(self):
        s = mo.past_sessions(PAST)
        self.assertEqual([x[1] for x in s], [2026, 2025, 2017])
        self.assertEqual(s[-1][2], 'https://documents.house.mo.gov/xml/171.zip')

    def test_zip(self):
        bills, members = mo.read_zip(zip_bytes())
        self.assertEqual(len(bills), 1)
        b = bills[0]
        self.assertEqual(b['bill'], 'HB 461')
        self.assertEqual(b['title'], 'Establishes the medical marijuana program')
        self.assertEqual([r['kind'] for r in b['house_rolls']], ['BillText', 'Amendment'])
        self.assertEqual(b['house_rolls'][0]['url'], 'https://documents.house.mo.gov/billtracking/bills171/rollcalls/038.004.pdf')
        self.assertEqual(b['senate_dates'], ['2017-04-10'])  # "Voted Do Pass (S)" is a committee action
        self.assertEqual(len(members), 3)
        self.assertEqual(mo.parse_date('Wed, 08 Mar 2017 00:00:00 GMT'), '2017-03-08')

    def test_roll(self):
        rc, problem = mo.parse_house_roll(ROLL)
        self.assertIsNone(problem)
        self.assertEqual(rc['date'], '2017-03-08')
        self.assertEqual((rc['session_day'], rc['number']), ('38', '4'))
        self.assertEqual(len(rc['votes']), 9)
        votes = dict(rc['votes'])
        self.assertEqual(votes['ADAMS'], 'Absent')
        self.assertEqual(votes['VAN SCHOIACK'], 'Present')
        self.assertEqual(votes['FITZWATER 144'], 'Yea')
        self.assertTrue(mo.house_passage('BillText', rc['motion']))
        self.assertFalse(mo.house_passage('Amendment', rc['motion']))
        self.assertFalse(mo.house_passage('BillText', 'HB 461 — HBs FOR PERFECTION : MEDICAL MARIJUANA'))
        # Real sheets print the sponsor and title, not the motion: the bill's own action line names it.
        b = mo.read_zip(zip_bytes())[0][0]
        self.assertEqual(b['house_actions'], [{'date': '2017-03-08', 'yes': 4, 'no': 2,
                                               'description': 'Third Read and Passed (H)'}])
        sheet = {'date': '2017-03-08', 'tally': {'yes': 4, 'no': 2, 'present': 1}}
        self.assertEqual(mo.house_action(b, sheet), 'Third Read and Passed (H)')
        self.assertIsNone(mo.house_action(b, dict(sheet, tally={'yes': 5, 'no': 2})))
        self.assertTrue(mo.house_passage('BillText', 'Third Read and Passed'))
        self.assertFalse(mo.house_passage('BillText', 'HINMAN (103) — CANNABIS — 6366H.02P'))
        bad, why = mo.parse_house_roll(ROLL.replace('Total No : 2', 'Total No : 3'))
        self.assertIsNone(bad)
        self.assertIn('no', why)
        self.assertIsNone(mo.parse_house_roll(ROLL.replace('P - VAN', 'Q - VAN'))[0])

    def test_members(self):
        _, members = mo.read_zip(zip_bytes())
        idx = mo.Members(members)
        key, p = idx.person('ADAMS', 2017)
        self.assertEqual((key, p['party'], p['district'], p['name']), ('H-adams-joe', 'D', '86', 'Joe Adams'))
        key, p = idx.person('FITZWATER 144', 2017)
        self.assertEqual((key, p['district']), ('H-fitzwater-paul', '144'))
        key, p = idx.person('DOGAN', 2017)
        self.assertEqual((key, p['party']), ('H-dogan', None))


class TestSenate(unittest.TestCase):
    def test_journal(self):
        self.assertEqual(mo.journal_date(JOURNAL), '2017-04-10')
        blocks = mo.journal_votes(JOURNAL)
        self.assertEqual(len(blocks), 2)
        lead, names, tally, problem = blocks[0]
        self.assertIsNone(problem)
        self.assertTrue(lead.startswith('On motion of Senator Rowden'))
        self.assertTrue(mo.names_bill(lead, 'HB 461'))
        self.assertFalse(mo.names_bill(lead, 'HB 46'))
        self.assertFalse(mo.names_bill(blocks[1][0], 'HB 461'))
        self.assertEqual(tally, {'yeas': 6, 'nays': 2, 'absent': 0, 'absent_with_leave': 1})
        votes = dict(names)
        self.assertEqual(votes['Brown (16)'], 'Yea')
        self.assertEqual(votes['Brown (26)'], 'Nay')
        self.assertEqual(votes['Wallingford'], 'Excused')
        self.assertEqual(len(votes), 9)
        key, p = mo.senate_person('Brown (26)')
        self.assertEqual((key, p['district'], p['last_name']), ('S-brown-26', '26', 'Brown'))


COLUMNS = """    On motion of Senator Gregory (15), SS for HCS for HB 2641, as amended, was read the 3rd time and
passed by the following vote:
     YEAS—Senators
Bean             Beck               Black              Brattin
Fitzwater        Gregory (15)       Gregory (21)       Thompson Rehder
                           Forty-Second Day - Tuesday, March 31, 2026                          831

Brown (16th Dist.) Williams—10

    NAYS—Senators
Brown (26)     Coleman—2

    Absent—Senators—None

    Absent with leave—Senator Roberts—1

    Vacancies—None

    The President declared the bill passed.
"""


class TestSenateColumns(unittest.TestCase):
    """The journal sets vote lists in rows of columns; the plain text reads them down each column."""

    def test_columns(self):
        (lead, names, tally, problem), = mo.journal_votes(COLUMNS)
        self.assertIsNone(problem)
        self.assertTrue(mo.names_bill(lead, 'HB 2641'))
        self.assertEqual(tally, {'yeas': 10, 'nays': 2, 'absent': 0, 'absent_with_leave': 1})
        votes = dict(names)
        self.assertEqual(votes['Thompson Rehder'], 'Yea')
        self.assertEqual(votes['Roberts'], 'Excused')
        self.assertEqual(mo.senate_person('Brown (16th Dist.)')[0], mo.senate_person('Brown (16)')[0])

    def test_count_mismatch(self):
        (_, _, _, problem), = mo.journal_votes(COLUMNS.replace('Williams—10', 'Williams—11'))
        self.assertEqual(problem, 'YEAS: printed 11, read 10')

    def test_gap_in_numbering(self):
        dates = {1: '2026-01-07', 2: '2026-01-08', 3: None, 4: '2026-01-12', 5: '2026-01-13'}

        class J(mo.Journals):
            def fetch(self, year, day):
                return f'DAY{day}', dates.get(day)

        j = J(None, mo.Deadline(5))
        self.assertEqual(j.find(2026, '2026-01-12', hi=5)[0], 'DAY4')
        self.assertEqual(j.find(2026, '2026-01-07', hi=5)[0], 'DAY1')


class TestRecord(unittest.TestCase):
    def test_build_and_render(self):
        bills, members = mo.read_zip(zip_bytes())
        b = bills[0]
        out = {'rolls': [], 'people': {}, 'skipped': [], 'notes': []}
        link = mo.BILL_PAGE.format(bill='HB461', year=2017)
        task = dict(b['house_rolls'][0], bill=b, year=2017, session='2017 Regular Session', bill_link=link,
                    members=mo.Members(members))

        class F:  # stands in for the Fetcher: hands back the text instead of PDF bytes
            log = []

            def get(self, url):
                return ROLL

        real = mo.pdf_text
        mo.pdf_text = lambda raw, layout=True: raw
        try:
            mo.house_worker([task], F(), mo.Deadline(5), out)
        finally:
            mo.pdf_text = real
        lead, names, tally, _ = mo.journal_votes(JOURNAL)[0]
        votes = []
        for n, v in names:
            k, p = mo.senate_person(n)
            out['people'][k] = p
            votes.append((k, v))
        out['rolls'].append({'session_name': '2017 Regular Session', 'year_start': 2017, 'year_end': 2017, 'bill': 'HB 461',
                             'title': b['title'], 'bill_link': link, 'date': '2017-04-10', 'chamber': 'S',
                             'committee': None, 'motion': lead, 'source': 'https://www.senate.mo.gov/17info/pdf-jrnl/DAY34.pdf',
                             'seq': 'j1', 'votes': votes, 'tally': tally, 'passage': mo.is_passage(lead)})
        rec = build_record('MO', out['rolls'], out['people'], mo.SOURCE, mo.RULES)
        self.assertEqual(len(rec['bills']), 1)
        self.assertEqual(len(rec['roll_calls']), 2)
        self.assertTrue(all(r['is_passage'] for r in rec['roll_calls']))
        h = next(r for r in rec['roll_calls'] if r['chamber'] == 'H')
        self.assertEqual((h['yea'], h['nay'], h['absent']), (5, 2, 1))
        self.assertEqual(rec['people']['MO-H-adams-joe']['party'], 'D')
        self.assertTrue(all(v['vote_text'] in VOTE_TEXTS for r in rec['roll_calls'] for v in r['votes']))
        self.assertEqual(rec['bills'][0]['state_link'], 'https://house.mo.gov/Bill.aspx?bill=HB461&year=2017&code=R')
        html = vote_pages.state_body('MO', 'Missouri', rec)
        self.assertIn('Missouri', html)
        self.assertIn('HB 461', html)


if __name__ == '__main__':
    unittest.main()
