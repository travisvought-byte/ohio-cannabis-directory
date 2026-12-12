"""Washington votes from the Legislature's own web services (pipeline/wa_votes.py), on made-up SOAP replies."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.wa_votes as wa  # noqa: E402
import vote_pages  # noqa: E402

NS = 'xmlns="http://WSLWebServices.leg.wa.gov/"'


def envelope(op, inner):
    return (f'<?xml version="1.0"?><soap:Envelope xmlns:soap="http://schemas.xmlsoap.org/soap/envelope/"><soap:Body>'
            f'<{op}Response {NS}><{op}Result>{inner}</{op}Result></{op}Response></soap:Body></soap:Envelope>').encode()


LEG = envelope('GetLegislationIntroducedSince', ''.join([
    '<Legislation><Biennium>2025-26</Biennium><BillId>HB 1001</BillId><BillNumber>1001</BillNumber><SubstituteVersion>0</SubstituteVersion>'
    '<EngrossedVersion>0</EngrossedVersion><OriginalAgency>House</OriginalAgency><ShortDescription>Concerning cannabis &amp; &lt;THC&gt; sales</ShortDescription>'
    '<IntroducedDate>2025-01-13T00:00:00</IntroducedDate><Sponsor>Doe</Sponsor><PrimeSponsorID>1</PrimeSponsorID>'
    '<LegalTitle>AN ACT Relating to cannabis retail</LegalTitle></Legislation>',
    '<Legislation><Biennium>2025-26</Biennium><BillId>SHB 1001</BillId><BillNumber>1001</BillNumber><SubstituteVersion>1</SubstituteVersion>'
    '<EngrossedVersion>0</EngrossedVersion><ShortDescription>Concerning cannabis sales</ShortDescription>'
    '<CurrentStatus><Status>C 12 L 25</Status><ActionDate>2025-04-20T00:00:00</ActionDate><HistoryLine>Effective date 7/27/2025.</HistoryLine></CurrentStatus></Legislation>',
    '<Legislation><Biennium>2025-26</Biennium><BillId>SB 5002</BillId><BillNumber>5002</BillNumber><ShortDescription>Concerning school buses</ShortDescription></Legislation>',
    '<Legislation><Biennium>2015-16</Biennium><BillId>HB 2000</BillId><BillNumber>2000</BillNumber><ShortDescription>Concerning marijuana</ShortDescription></Legislation>',
]))
ROLLS = envelope('GetRollCalls',
    '<RollCall><Agency>House</Agency><BillId>SHB 1001</BillId><Biennium>2025-26</Biennium><Motion>3rd Reading &amp; Final Passage</Motion>'
    '<SequenceNumber>12</SequenceNumber><VoteDate>2025-03-01T10:00:00</VoteDate><YeaVotes><Count>60</Count></YeaVotes><NayVotes><Count>37</Count></NayVotes>'
    '<AbsentVotes><Count>0</Count></AbsentVotes><ExcusedVotes><Count>1</Count></ExcusedVotes>'
    '<Votes><Vote><MemberId>1</MemberId><Name>Doe</Name><VOte>Yea</VOte></Vote><Vote><MemberId>2</MemberId><Name>Roe</Name><VOte>Nay</VOte></Vote></Votes></RollCall>')
SPONSORS = envelope('GetSponsors',
    '<Member><Id>1</Id><Name>Doe</Name><LongName>Representative Doe</LongName><Agency>House</Agency><Acronym>DOE</Acronym><Party>D</Party>'
    '<District>12</District><FirstName>Jane</FirstName><LastName>Doe</LastName></Member>'
    '<Member><Id>2</Id><Name>Roe</Name><Agency>House</Agency><Party>R</Party><District>7</District><FirstName>Rick</FirstName><LastName>Roe</LastName></Member>')


class WashingtonVotes(unittest.TestCase):
    def record(self):
        versions = wa.items(wa.result_of(LEG, 'GetLegislationIntroducedSince'))
        picked = wa.pick_bills(versions, 2017)
        self.assertEqual(list(picked), [('2025-26', '1001')])
        rolls = {'1001': wa.items(wa.result_of(ROLLS, 'GetRollCalls'))}
        members = wa.member_index(wa.items(wa.result_of(SPONSORS, 'GetSponsors')))
        return wa.state_record([('2025-26', picked, rolls, members)])

    def test_record(self):
        rec = self.record()
        self.assertEqual(rec['state'], 'WA')
        bill = rec['bills'][0]
        self.assertEqual(bill['bill_number'], 'HB 1001')
        self.assertEqual(bill['title'], 'Concerning cannabis sales')
        self.assertEqual(bill['versions'], ['HB 1001', 'SHB 1001'])
        self.assertEqual(bill['status'], 'C 12 L 25')
        rc = rec['roll_calls'][0]
        self.assertTrue(rc['is_passage'])
        self.assertEqual((rc['yea'], rc['nay'], rc['nv']), (60, 37, 1))
        self.assertEqual([v['vote_text'] for v in rc['votes']], ['Yea', 'Nay'])
        doe = rec['people']['WA-1']
        self.assertEqual((doe['name'], doe['party'], doe['district'], doe['role']), ('Jane Doe', 'D', 'House District 12', 'Rep'))

    def test_page(self):
        rec = self.record()
        html = vote_pages.state_body('WA', 'Washington', rec)
        self.assertIn('Jane Doe', html)
        self.assertIn('app.leg.wa.gov', html)
        self.assertIn('Concerning cannabis sales', html)


if __name__ == '__main__':
    unittest.main()
