"""California positions from the Legislature's bill analyses (pipeline/positions_ca.py).

The .txt fixtures are trimmed text of real analyses (pdftotext -layout of the committees' own PDFs, read December 21,
2026): Assembly Business and Professions, April 18 and 25 and June 27, 2023, and Senate Public Safety on AB 1616 (2023).
The pubinfo archive here is built in the test from those texts; the table row values are made up for the test.
"""
import io
import json
import re
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pipeline.positions_ca as ca

FIX = ROOT / 'tests' / 'fixtures' / 'positions' / 'ca'


def fixture(name):
    return (FIX / name).read_text(encoding='utf-8')


def orgs(parsed):
    return {e['organization']: e for e in parsed['entries']}


class ParseRealAnalyses(unittest.TestCase):
    def test_assembly_lists_across_a_page_break(self):
        p = ca.parse_analysis(fixture('asm-bp-ab1207-2023-04-18.txt'))
        o = orgs(p)
        self.assertEqual(len([e for e in p['entries'] if e['position'] == 'Support']), 30)
        self.assertEqual(o['Youth Forward']['position'], 'Support')
        self.assertEqual(o['California NORML']['position'], 'Oppose')
        self.assertEqual(o['California NORML']['position_as_filed'], 'REGISTERED OPPOSITION')
        self.assertIn('Shasta County Chemical People, INC.', o)
        self.assertNotIn('AB 1207', o)
        self.assertEqual(p['bill_version'], 'As Amended March 16, 2023')
        self.assertEqual(p['hearing_date'], 'April 18, 2023')

    def test_sponsors_and_none_on_file(self):
        o = orgs(ca.parse_analysis(fixture('asm-bp-ab351-2023-04-18.txt')))
        self.assertEqual(set(o), {'California Cannabis Manufacturers Association', 'Kiva Confections',
                                  'California Cannabis Industry Association'})
        self.assertTrue(o['Kiva Confections']['sponsor'])
        self.assertEqual(o['Kiva Confections']['position_as_filed'], 'REGISTERED SUPPORT (co-sponsor)')
        self.assertFalse(o['California Cannabis Industry Association']['sponsor'])
        o = orgs(ca.parse_analysis(fixture('asm-bp-sb540-2023-06-27.txt')))
        self.assertEqual(len(o), 15)
        self.assertEqual(o['California Cannabis Industry Association']['notes'], ['Sponsor'])
        self.assertIn('Weedmaps', o)

    def test_unless_amended_is_amend_with_the_filed_wording(self):
        o = orgs(ca.parse_analysis(fixture('asm-bp-ab481-2023-04-25.txt')))
        e = o['California Dental Assistants Association']
        self.assertEqual((e['position'], e['position_as_filed']), ('Amend', 'REGISTERED OPPOSITION (unless amended)'))
        self.assertNotIn('One Individual', o)
        self.assertEqual(o['Western Dental Services, INC.']['position'], 'Support')

    def test_senate_semicolon_lists_and_source(self):
        o = orgs(ca.parse_analysis(fixture('sen-ps-ab1616-2023.txt')))
        self.assertEqual(o['California Cannabis Industry Association']['position_as_filed'], 'Source')
        self.assertTrue(o['California Cannabis Industry Association']['sponsor'])
        self.assertEqual(o['Rural County Representatives of California']['position'], 'Support')
        self.assertEqual(o['Asian Americans Advancing Justice - Asian Law Caucus']['position'], 'Oppose')
        self.assertEqual(o['Ella Baker Center for Human Rights']['position'], 'Oppose')
        self.assertEqual(len(o), 10)


class ParseOtherLayouts(unittest.TestCase):
    """Layouts the analyses also use (older Assembly sub-headings, Senate floor "(Verified ...)"), written for the test."""

    def test_older_assembly_subheadings(self):
        text = ('REGISTERED SUPPORT / OPPOSITION:\n\nSupport\n\nGroup A (Sponsor)\nGroup B\n\nSupport If Amended\n\nGroup C\n\n'
                'Opposition\n\nGroup D\n12 individuals\n\nOppose Unless Amended\n\nGroup E\n\nAnalysis Prepared by: X / B. & P.\n')
        o = orgs(ca.parse_analysis(text))
        self.assertEqual({k: v['position'] for k, v in o.items()},
                         {'Group A': 'Support', 'Group B': 'Support', 'Group C': 'Amend', 'Group D': 'Oppose', 'Group E': 'Amend'})
        self.assertEqual(o['Group C']['position_as_filed'], 'Support If Amended')
        self.assertEqual(o['Group E']['position_as_filed'], 'Oppose Unless Amended')

    def test_senate_floor_verified(self):
        text = ('SUPPORT: (Verified 8/27/24)\n\nGroup A (source)\nGroup B\n\nOPPOSITION: (Verified 8/27/24)\n\nNone received\n\n'
                'ARGUMENTS IN SUPPORT: The author states that the bill does many things for many people in the state.\n')
        p = ca.parse_analysis(text)
        o = orgs(p)
        self.assertEqual(set(o), {'Group A', 'Group B'})
        self.assertEqual(o['Group A']['verified'], 'Verified 8/27/24')
        self.assertTrue(o['Group A']['sponsor'])

    def test_body_text_is_not_a_list(self):
        text = 'Support for this bill comes from many quarters.\nOpposition was not received.\nSUBJECT: Cannabis.\n'
        self.assertEqual(ca.parse_analysis(text)['entries'], [])


class FakeFetcher:
    """Serves one in-memory archive by byte ranges, like the Legislature's server."""

    def __init__(self, blobs):
        self.blobs, self.calls = blobs, []

    def get(self, url, headers=None, quiet=False, **_):
        data = self.blobs[url]
        rng = (headers or {}).get('Range')
        self.calls.append((url, rng))
        if not rng:
            return data
        m = re.match(r'bytes=(\d*)-(\d*)$', rng)
        if not m.group(1):
            return data[-int(m.group(2)):]
        return data[int(m.group(1)):int(m.group(2)) + 1]


def dat_row(values):
    return '\t'.join('NULL' if v is None else f'`{v}`' for v in values)


class ReadArchive(unittest.TestCase):
    def build(self):
        bid = '202320240AB1207'
        rows = [
            ['900001', bid, 'A', 'Committee', 'CX01', 'Assembly Business and Professions', None, '2023-04-17 00:00:00',
             '2023-03-16 00:00:00', '1', 'BILL_ANALYSIS_TBL_1.lob', 'N', 'Y', 'X', '2023-04-17 10:00:00'],
            ['900002', '202320240AB9999', 'A', 'Committee', 'CX01', 'Assembly Business and Professions', None,
             '2023-04-17 00:00:00', None, '1', 'BILL_ANALYSIS_TBL_2.lob', 'N', 'Y', 'X', '2023-04-17 10:00:00'],
            ['900003', bid, 'S', 'Committee', 'CS44', 'Senate Public Safety', None, '2023-06-26 00:00:00', None, '1',
             'BILL_ANALYSIS_TBL_3.lob', 'N', 'Y', 'X', '2023-06-26 10:00:00'],
        ]
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('BILL_TBL.dat', 'x' * 5000)
            z.writestr('BILL_ANALYSIS_TBL.dat', '\n'.join(dat_row(r) for r in rows) + '\n')
            z.writestr('BILL_ANALYSIS_TBL_1.lob', fixture('asm-bp-ab1207-2023-04-18.txt'))
            z.writestr('BILL_ANALYSIS_TBL_2.lob', fixture('asm-bp-ab481-2023-04-25.txt'))
            z.writestr('BILL_ANALYSIS_TBL_3.lob', '<html><body><pre>' + fixture('sen-ps-ab1616-2023.txt').replace('&', '&amp;') + '</pre></body></html>')
        return bid, buf.getvalue()

    def test_reads_only_the_cannabis_bills_analyses(self):
        bid, blob = self.build()
        url = ca.BASE + 'pubinfo_2023.zip'
        load = io.BytesIO()
        with zipfile.ZipFile(load, 'w') as z:
            z.writestr('capublic.sql', 'CREATE TABLE `bill_analysis_tbl` (\n  `analysis_id` decimal(22,0) NOT NULL,\n'
                       + ''.join(f'  `{c}` varchar(10),\n' for c in ca.DEFAULT_COLUMNS[1:]) + '  PRIMARY KEY (`analysis_id`)\n) ENGINE=InnoDB;\n')
        fake = FakeFetcher({url: blob, ca.LOAD_ZIP: load.getvalue()})
        votes = {'sessions': [{'session_name': '2023-2024 Regular Session', 'year_start': 2023, 'archive': url}],
                 'bills': [{'bill_id': bid, 'bill_number': 'AB 1207', 'title': 'Cannabis: labeling and advertising.',
                            'session_name': '2023-2024 Regular Session'}]}
        with tempfile.TemporaryDirectory() as d:
            vp = Path(d) / 'CA.json'
            vp.write_text(json.dumps(votes), encoding='utf-8')
            pos, att = ca.positions(fetcher=fake, votes_path=vp, previous_path=Path(d) / 'none.json')
        self.assertIsNotNone(pos)
        self.assertEqual({p['bill'] for p in pos}, {'AB 1207'})
        self.assertNotIn('California Dental Association', {p['organization'] for p in pos})
        committees = {p['committee'] for p in pos}
        self.assertEqual(committees, {'Assembly Business and Professions', 'Senate Public Safety'})
        norml = next(p for p in pos if p['organization'] == 'California NORML')
        self.assertEqual((norml['position'], norml['position_dates'], norml['house']), ('Oppose', '2023-04-17', 'Assembly'))
        self.assertEqual(norml['source']['member'], 'BILL_ANALYSIS_TBL_1.lob')
        self.assertEqual(norml['session'], '2023-2024 Regular Session')
        self.assertEqual(norml['analysis']['amendment_date'], '2023-03-16 00:00:00')
        self.assertEqual(norml['topic'], ca.topic_of('Cannabis: labeling and advertising.'))
        ps = next(p for p in pos if p['organization'] == 'Asian Americans Advancing Justice - Asian Law Caucus')
        self.assertEqual(ps['house'], 'Senate')
        read = next(a for a in att if a.get('read_on') and a['url'] == url)
        self.assertEqual((read['analysis_rows'], read['analyses_read']), (2, 2))
        self.assertEqual(read['columns_from'], 'pubinfo_load.zip')
        self.assertTrue(all(r for u, r in fake.calls if u == url))  # the archive is only ever read by byte ranges

    def test_archive_size_from_tail(self):
        _bid, blob = self.build()
        self.assertEqual(ca.archive_size(blob[-70:]), len(blob))

    def test_unreadable_archive_keeps_previous_positions(self):
        url = ca.BASE + 'pubinfo_2023.zip'

        class Refuses(FakeFetcher):
            def get(self, url, **kw):
                raise PermissionError('robots.txt disallows')

        votes = {'sessions': [{'session_name': 'S', 'year_start': 2023, 'archive': url}],
                 'bills': [{'bill_id': '202320240AB1', 'bill_number': 'AB 1', 'session_name': 'S'}]}
        with tempfile.TemporaryDirectory() as d:
            vp = Path(d) / 'CA.json'
            vp.write_text(json.dumps(votes), encoding='utf-8')
            pos, att = ca.positions(fetcher=Refuses({}), votes_path=vp)
        self.assertIsNone(pos)
        self.assertTrue(any(a.get('tried_on') and 'robots' in a['result'] for a in att))


def make_docx(lines, table_rows=()):
    """A minimal Word (.docx) file: one paragraph per line, then a table, as the pubinfo .lob documents are."""
    from xml.sax.saxutils import escape
    w = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'

    def p(text):
        parts = text.split('\t')
        runs = '<w:tab/>'.join(f'<w:t xml:space="preserve">{escape(t)}</w:t>' for t in parts)
        return f'<w:p><w:r>{runs}</w:r></w:p>'
    body = ''.join(p(l) for l in lines)
    if table_rows:
        body += '<w:tbl>' + ''.join('<w:tr>' + ''.join(f'<w:tc>{p(c)}</w:tc>' for c in row) + '</w:tr>'
                                    for row in table_rows) + '</w:tbl>'
    xml = f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{w}"><w:body>{body}</w:body></w:document>'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr('[Content_Types].xml', '<Types/>')
        z.writestr('word/document.xml', xml)
    return buf.getvalue()


class ReadDocx(unittest.TestCase):
    def test_word_document(self):
        data = make_docx(fixture('asm-bp-ab351-2023-04-18.txt').splitlines())
        self.assertTrue(data.startswith(b'PK'))
        o = orgs(ca.parse_analysis(ca.doc_text(data)))
        self.assertEqual(o['Kiva Confections']['position_as_filed'], 'REGISTERED SUPPORT (co-sponsor)')

    def test_local_government_sorted_form_is_one_name(self):
        self.assertEqual([c.strip() for c in ca.split_list('League of California Cities; San Mateo; County of; Los Angeles; City of')],
                         ['League of California Cities', 'San Mateo, County of', 'Los Angeles, City of'])

    def test_tabs_and_table_rows(self):
        text = ca.doc_text(make_docx(['SB 1\tPage 2', 'SUPPORT:'], [('Alpha League', ''), ('Beta Council',)]))
        self.assertEqual(text.splitlines(), ['SB 1\tPage 2', 'SUPPORT:', 'Alpha League', 'Beta Council'])


@unittest.skipUnless(shutil.which('pdftotext'), 'poppler-utils not installed')
class ReadPdf(unittest.TestCase):
    def test_pdf_document(self):
        from reportlab.lib.pagesizes import letter
        from reportlab.pdfgen import canvas
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=letter)
        y = 740
        for line in fixture('asm-bp-ab351-2023-04-18.txt').splitlines():
            c.drawString(50, y, line)
            y -= 14
        c.save()
        o = orgs(ca.parse_analysis(ca.doc_text(buf.getvalue())))
        self.assertEqual(o['Kiva Confections']['position_as_filed'], 'REGISTERED SUPPORT (co-sponsor)')


if __name__ == '__main__':
    unittest.main()
