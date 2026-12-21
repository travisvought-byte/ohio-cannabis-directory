"""Missouri positions (pipeline/positions_mo.py) on trimmed copies of real House records: the 2026 HB 2641 bill XML,
its committee bill summary and its witness appearance forms (pdftotext -layout text, read December 21, 2026), and the
testimony sections of three older committee summaries (2018 HB 1554, 2019 HB 341, 2023 HB 644)."""
import io
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline import positions_mo as p

FX = Path(__file__).resolve().parent / 'fixtures' / 'positions' / 'mo'
XML = (FX / '261-HB2641.xml').read_text(encoding='utf-8')
SUMMARY = (FX / 'HB2641C.txt').read_text(encoding='utf-8')
FORMS = (FX / 'HB2641Testimony1-13.txt').read_text(encoding='utf-8')
SUMMARY_URL = 'https://documents.house.mo.gov/billtracking/bills261/sumpdf/HB2641C.pdf'
FORMS_URL = 'https://documents.house.mo.gov/billtracking/bills261/witnesses/HB2641Testimony1-13.pdf'
ZIP_URL = 'https://documents.house.mo.gov/xml/261.zip'
PAST = """<ul><li><a href="https://documents.house.mo.gov/xml/261.zip">2026 Regular Session</a></li>
<li><a href="https://documents.house.mo.gov/xml/254.zip">2025 2nd Extraordinary Session</a></li></ul>"""
OTHER = '<ROOT><BillInformation><BillNumber>HB2</BillNumber><Title><LongTitle>Modifies school calendars</LongTitle></Title>' \
        '</BillInformation></ROOT>'


def session_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('261/261-HB2641.xml', XML)
        z.writestr('261/261-HB2.xml', OTHER)
    return buf.getvalue()


def bill():
    import xml.etree.ElementTree as ET
    root = ET.fromstring(XML)
    return p.read_bill_xml(next(e for e in root.iter() if e.tag == 'BillInformation'))


class FakeFetcher:
    def __init__(self, pages):
        self.pages, self.log, self.asked = pages, [], []

    def get(self, url, **_):
        self.asked.append(url)
        if 'house.mo.gov/Bill.aspx' in url:
            self.log.append({'url': url, 'tried_on': 'today', 'result': 'skipped: robots.txt disallows'})
            raise PermissionError(url)
        if url not in self.pages:
            self.log.append({'url': url, 'tried_on': 'today', 'result': 'failed: HTTP Error 404'})
            raise RuntimeError(url)
        self.log.append({'url': url, 'read_on': 'today'})
        return self.pages[url]


class BillXml(unittest.TestCase):
    def test_bill_fields(self):
        b = bill()
        self.assertEqual(b['bill'], 'HB 2641')
        self.assertEqual(b['title'], 'Creates provisions relating to cannabis')
        self.assertEqual(b['short_title'], 'CANNABIS')
        self.assertEqual([s['url'] for s in p.committee_summaries(b)], [SUMMARY_URL])
        self.assertEqual(b['witness'], [{'url': FORMS_URL, 'description': '1-13'}])
        self.assertEqual(b['hearings'][0], {'committee': 'Crime and Public Safety', 'date': '2026-01-13',
                                            'location': 'House Hearing Room 1', 'comments': '',
                                            'time': '4:00 PM or upon adjournment (whichever is later)'})

    def test_zip_keeps_cannabis_bills_only(self):
        self.assertEqual([b['bill'] for b in p.zip_bills(session_zip())], ['HB 2641'])
        self.assertEqual(sorted(b['bill'] for b in p.zip_bills(session_zip(), wanted={'HB 2'})), ['HB 2', 'HB 2641'])


class Forms(unittest.TestCase):
    def test_every_form_and_field(self):
        forms = p.parse_forms(FORMS)
        self.assertEqual(len(forms), 27)
        kinds = [f['witness_type'] for f in forms]
        self.assertEqual((kinds.count('Individual'), kinds.count('Business/organization'), kinds.count('Registered lobbyist')),
                         (11, 9, 7))
        kelly = next(f for f in forms if f['name'] == 'PAT KELLY')
        self.assertEqual(kelly, {'bill': 'HB 2641', 'date': '1/13/2026', 'committee': 'Crime and Public Safety',
                                 'name': 'PAT KELLY', 'phone': '314-786-4747',
                                 'organization': 'MUNICIPAL LEAGUE OF METRO ST. LOUIS', 'title': 'EXECUTIVE DIRECTOR',
                                 'address': '11911 DORSETT ROAD', 'city': 'MARYLAND HEIGTHS', 'state': 'MO', 'zip': '63043',
                                 'email': 'pkelly@stlmuni.org', 'attendance': 'Written', 'submit_date': '1/13/2026 1:55 PM',
                                 'witness_type': 'Registered lobbyist'})
        digi = next(f for f in forms if f['name'] == 'CHRIS DIGIUSEPPI')
        self.assertEqual((digi['witness_type'], digi['organization']), ('Individual', ''))


class Summary(unittest.TestCase):
    def test_lists(self):
        lists = p.testimony_lists(SUMMARY)
        self.assertEqual([(w, a) for w, a, _, _ in lists], [('for', 'In person'), ('against', 'In person'), ('on', 'In person')])
        self.assertEqual(lists[1][2], ['Arnie C. Dienoff', 'Nathan Simpson, Canna Corner',
                                       'Missouri Beer Wholesalers Association', 'Shaman Botanicals, and Shaman Pharma LLC',
                                       'Russ Lyons'])
        self.assertEqual(lists[0][3], 'Testifying in person for the bill')
        self.assertEqual(p.committee_of(SUMMARY), 'Crime and Public Safety')

    def test_records(self):
        b = bill()
        rows = p.bill_records(b, SUMMARY, {'url': SUMMARY_URL, 'name': 'House Committee Substitute', 'lr': '6366H.02C'},
                              p.parse_forms(FORMS), [FORMS_URL], '2026 Regular Session')
        got = [(r['position'], r['organization']) for r in rows]
        self.assertEqual(got, [
            ('Support', 'Missouri Petroleum & Convenience Assn. (MPCA)'), ('Support', 'Municipal League Of Metro St. Louis'),
            ('Support', 'MoCannTrade'), ('Support', 'Great States Strategy'),
            ('Oppose', 'Canna Corner'), ('Oppose', 'Missouri Beer Wholesalers Association'),
            ('Oppose', 'Shaman Botanicals, and Shaman Pharma LLC'),
            ('On (neither for nor against)', 'MoHemp'), ('On (neither for nor against)', 'Mo Hemp Trade Association'),
            ('On (neither for nor against)', 'Hemp Beverage Alliance'), ('On (neither for nor against)', 'Grateful Headz'),
            ('On (neither for nor against)', 'Grunt Style Foundation')])
        # legislators and people who came for themselves are left out
        names = ' '.join(r['organization'] for r in rows)
        for left_out in ('Hinman', 'Digiuseppi', 'Wiegert', 'Dienoff', 'Lyons', 'Vega'):
            self.assertNotIn(left_out, names)
        canna = next(r for r in rows if r['organization'] == 'Canna Corner')
        self.assertEqual(canna['witnesses'][0]['name'], 'NATHAN SIMPSON')
        self.assertEqual(canna['witnesses'][0]['city'], 'WRIGHT CITY')
        self.assertEqual(canna['position_as_filed'], 'Testifying in person against the bill')
        self.assertEqual(canna['position_dates'], '2026-01-13')
        self.assertEqual(canna['committee'], 'Crime and Public Safety')
        self.assertEqual(canna['source'], {'name': p.SUMMARY_SOURCE, 'url': SUMMARY_URL})
        headz = next(r for r in rows if r['organization'] == 'Grateful Headz')
        self.assertEqual([w['name'] for w in headz['witnesses']], ['JAMIE TURNER'])  # the form for the person named
        self.assertEqual(p.forms_without_position(p.parse_forms(FORMS), rows),
                         ['D.B. MCCRACKEN LAW, LLC', 'FREEDOM PRINCIPLE MO'])

    def test_older_summaries_without_forms(self):
        cases = {
            'HB0341C.txt': [('Support', 'Veterans Of Foreign Wars-Missouri Association of Veterans Organizations'),
                            ('Support', 'Law Enforcement Action Partnership'),
                            ('Support', 'Missouri Association of Criminal Defense Lawyers'), ('Support', 'Empower Missouri')],
            'HB1554C.txt': [('Support', 'Project-422'), ('Support', 'Missouri Association of Veterans Organizations'),
                            ('Support', 'Veterans Alliance for Compassionate Access'), ('Support', 'VFW/MAVO'),
                            ('Support', 'Abigail Alliance for Better Access to Developmental Drugs'),
                            ('Support', 'American Civil Liberties Union of Missouri'),
                            ('Oppose', 'Missouri Association of Prosecuting Attorneys')],
            'HB0644C.txt': [('Support', 'Department of Health and Senior Services')],
        }
        for name, want in cases.items():
            text = (FX / name).read_text(encoding='utf-8')
            rows = p.bill_records({'bill': 'HB 1', 'title': 'medical marijuana', 'hearings': []}, text, {'url': 'u'}, [], [], 's')
            self.assertEqual([(r['position'], r['organization']) for r in rows], want, name)

    def test_people_and_orgs(self):
        self.assertTrue(p.looks_like_person('Arnie C. Dienoff'))
        self.assertTrue(p.looks_like_person('Paul Vega Jr'))
        self.assertFalse(p.looks_like_person('Empower Missouri'))
        self.assertFalse(p.looks_like_person('MoCannTrade'))
        self.assertTrue(p.same_org('Missouri Beer Wholesalers Association', 'MISSOURI BEER WHOLESALERS ASSOC.'))
        self.assertFalse(p.same_org('MoHemp', 'Mo Hemp Trade Association'))


class Run(unittest.TestCase):
    def pages(self):
        return {p.mv.PAST: PAST.encode(), ZIP_URL: session_zip(), SUMMARY_URL: b'SUMMARY', FORMS_URL: b'FORMS'}

    def text(self, raw):
        return {b'SUMMARY': SUMMARY, b'FORMS': FORMS}[raw]

    def test_positions(self):
        f = FakeFetcher(self.pages())
        with mock.patch.object(p.mv, 'pdf_text', self.text), mock.patch.object(p, 'VOTES_FILE', FX / 'missing.json'):
            rows, attempts = p.positions(fetcher=f)
        self.assertEqual(len(rows), 12)
        self.assertNotIn('https://documents.house.mo.gov/xml/254.zip', f.asked)  # regular sessions only
        self.assertTrue(any(a.get('result') == 'skipped: robots.txt disallows' for a in attempts))
        self.assertTrue(any('Senate Witness System' in (a.get('result') or '') for a in attempts))
        done = next(a for a in attempts if a.get('url') == SUMMARY_URL and 'organizations' in (a.get('result') or ''))
        self.assertIn('12 organizations; 27 witness forms; 2 organizations on forms only', done['result'])
        self.assertEqual({r['session'] for r in rows}, {'2026 Regular Session'})
        self.assertEqual(rows[0]['bill_xml'], ZIP_URL)

    def test_closed_source(self):
        f = FakeFetcher({})
        rows, attempts = p.positions(fetcher=f)
        self.assertIsNone(rows)
        self.assertTrue(any(a.get('url') == p.mv.PAST for a in attempts))

    def test_budget(self):
        f = FakeFetcher(self.pages())
        with mock.patch.object(p.mv, 'pdf_text', self.text), mock.patch.object(p, 'VOTES_FILE', FX / 'missing.json'):
            rows, attempts = p.positions(fetcher=f, budget=-1)
        self.assertEqual(rows, None)  # nothing from the House was read in time: the runner keeps the previous data
        self.assertTrue(any(a.get('result') == 'not read: time budget used up' for a in attempts))


if __name__ == '__main__':
    unittest.main()
