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


if __name__ == '__main__':
    unittest.main()
