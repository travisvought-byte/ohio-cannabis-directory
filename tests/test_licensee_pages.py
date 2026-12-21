"""The licensed-business pages (licensee_pages.py): every record reachable without JavaScript, finder data
matches the ledgers and carries no people fields, every control has a label."""
import json
import re
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import licensee_pages as lp  # noqa: E402
from pipeline.common import PRIVATE_FIELDS  # noqa: E402

LEDGERS = lp.load_ledgers()
PAGES = lp.pages()
NAMES = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))['jurisdictions']


class Pages(unittest.TestCase):
    def test_every_record_is_on_exactly_one_server_rendered_page(self):
        for code, led in LEDGERS.items():
            name = NAMES[code]
            prefix = lp.state_slug(name) + '-'
            mine = {n: t for n, t in PAGES.items() if n.startswith(prefix) and n.endswith('-cannabis-licenses.html')}
            seen = Counter()
            for text in mine.values():
                seen.update(re.findall(r'<tr id="(us-[a-z]{2}-[^"]+)"', text))
            ids = {r['id'] for r in led['records']}
            self.assertEqual(set(seen), ids, code)
            self.assertEqual(max(seen.values()), 1, code)

    def test_finder_data_matches_the_ledger_and_has_no_people(self):
        for code, led in LEDGERS.items():
            path = ROOT / f'data/licensee-finder/{code}.json'
            self.assertTrue(path.exists(), f'{path.name}: run python build_national.py')
            data = json.loads(path.read_text(encoding='utf-8'))
            self.assertEqual(len(data['rows']), len(led['records']), code)
            self.assertFalse(set(data['fields']) & set(PRIVATE_FIELDS))
            self.assertNotRegex(path.read_text(encoding='utf-8'), r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
            pages = {row[data['fields'].index('page')] for row in data['rows']}
            self.assertFalse(pages - set(PAGES), code)

    def test_controls_have_labels_and_pages_name_their_sources(self):
        for name, text in PAGES.items():
            for cid in re.findall(r'<(?:input|select)[^>]* id="([^"]+)"', text):
                self.assertIn(f'<label for="{cid}">', text, (name, cid))
            if name != lp.HUB:
                self.assertIn('id="sources"', text, name)
                self.assertRegex(text, r'retrieved [A-Z][a-z]+ \d{1,2}, \d{4}', name)

    def test_state_pages_link_from_the_hub_and_the_state_guide(self):
        hub = PAGES[lp.HUB]
        for code in LEDGERS:
            self.assertIn(f'href="{lp.state_page_name(NAMES[code])}"', hub, code)
            self.assertIn(lp.state_page_name(NAMES[code]), lp.state_link(code, NAMES[code]), code)

    def test_ohio_is_the_heart_of_america(self):
        if 'OH' not in LEDGERS:
            self.skipTest('no Ohio ledger yet')
        text = PAGES[lp.state_page_name('Ohio')]
        self.assertIn('Ohio, the Heart of America', text)
        self.assertNotIn('Heart of It All', text)


class StorePages(unittest.TestCase):
    """One page per dispensary the state lists at a street address (December 21, 2026)."""

    def test_every_listed_dispensary_has_one_page(self):
        names = lp.store_names()
        for code, led in LEDGERS.items():
            want = {r['id'] for r in led['records'] if lp.is_store(code, r)}
            self.assertEqual(want, {i for i in names if i in {r['id'] for r in led['records']}}, code)
        self.assertEqual(len(set(names.values())), len(names))
        for page in names.values():
            self.assertIn(page, PAGES)

    def test_a_store_page_shows_its_record_and_source(self):
        names = lp.store_names()
        for code, led in LEDGERS.items():
            for r in led['records']:
                page = names.get(r['id'])
                if not page:
                    continue
                text = PAGES[page]
                self.assertIn(lp.nat.esc(r['street']), text, page)
                if r.get('license_number'):
                    self.assertIn(lp.nat.esc(r['license_number']), text, page)
                if r.get('phone'):
                    self.assertIn('href="tel:', text, page)
                self.assertIn('https://www.google.com/maps/search/?api=1&amp;query=', text, page)
                self.assertIn('id="sources"', text, page)
                self.assertRegex(text, r'retrieved [A-Z][a-z]+ \d{1,2}, \d{4}', page)
                self.assertIn(f'href="{lp.STORE_CSS_HREF}"', text, page)
                self.assertNotIn('<style>' + lp.nat.CSS, text, page)
                self.assertIn('ninas-map.com', text, page)
                self.assertIn('the-reefer', text.lower(), page)

    def test_county_tables_link_each_store_page(self):
        names = lp.store_names()
        linked = set()
        for name, text in PAGES.items():
            if name.endswith('-cannabis-licenses.html'):
                linked.update(re.findall(r'<th scope="row"><a href="([^"]+-dispensary-[^"]+\.html)">', text))
        self.assertEqual(linked, set(names.values()))

    def test_structured_data_only_says_what_the_record_says(self):
        prev = lp.nat.ORIGIN
        lp.nat.ORIGIN = 'https://the-reefer.com'
        try:
            names = lp.store_names()
            for code, led in LEDGERS.items():
                stores = [r for r in led['records'] if r['id'] in names]
                for r in stores[:40]:
                    ld = lp.store_ld(code, r, names[r['id']], r.get('website'))
                    self.assertEqual(ld['@type'], 'Store')
                    self.assertTrue(ld['address']['streetAddress'].startswith(r['street']), r['id'])
                    self.assertEqual('geo' in ld, lp.real_point(r), r['id'])
                    self.assertEqual(ld.get('sameAs'), [r['website']] if r.get('website') else None)
        finally:
            lp.nat.ORIGIN = prev

    def test_shared_stylesheet_is_current(self):
        self.assertEqual(lp.STORE_CSS_FILE.read_text(encoding='utf-8'), lp.nat.CSS, 'run python build_national.py')


if __name__ == '__main__':
    unittest.main()
