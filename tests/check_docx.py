"""Check .docx files the site makes in the browser (assets/compliance-docx.js): a sound ZIP, parts that parse, and real
Word headings, lists, tables and links. Usage: python3 tests/check_docx.py file.docx [...]"""
import sys
import xml.etree.ElementTree as ET
import zipfile

W = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
R = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}'

for path in sys.argv[1:]:
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None, path
        parts = {n: ET.fromstring(z.read(n)) for n in z.namelist()}
    doc = parts['word/document.xml']
    rels = {r.get('Id') for r in parts['word/_rels/document.xml.rels']}
    styles = {s.get(W + 'styleId') for s in parts['word/styles.xml'].iter(W + 'style')}
    nums = {n.get(W + 'numId') for n in parts['word/numbering.xml'].iter(W + 'num')}
    used = [s.get(W + 'val') for s in doc.iter(W + 'pStyle')]
    assert set(used) <= styles, set(used) - styles
    assert {n.get(W + 'val') for n in doc.iter(W + 'numId')} <= nums, path
    links = [h for h in doc.iter(W + 'hyperlink') if h.get(R + 'id')]
    assert links and {h.get(R + 'id') for h in links} <= rels, path
    marks = {b.get(W + 'name') for b in doc.iter(W + 'bookmarkStart')}
    assert {h.get(W + 'anchor') for h in doc.iter(W + 'hyperlink') if h.get(W + 'anchor')} <= marks, path
    tables = list(doc.iter(W + 'tbl'))
    assert tables and used.count('Heading1') >= 1 and used.count('Heading2') >= 5, path
    for t in tables:
        grid = len(t.find(W + 'tblGrid'))
        assert all(len(r.findall(W + 'tc')) == grid for r in t.findall(W + 'tr')), path
        for c in t.iter(W + 'tc'):  # Word refuses a cell that does not end in a paragraph
            assert c[-1].tag == W + 'p', path
    assert any(True for _ in doc.iter(W + 'numPr')), path
print(f'PASS: {len(sys.argv) - 1} Word files are sound packages with headings, lists, tables and links.')
