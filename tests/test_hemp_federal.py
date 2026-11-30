"""The federal hemp rules page (owner direction, November 30, 2026): it exists, cites only primary sources with a
check date, links every state, and every state page links back to it from its law section."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build_national  # noqa: E402
import hemp_federal  # noqa: E402

PERM = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))
DATA = json.loads((ROOT / 'data/hemp-federal.json').read_text(encoding='utf-8'))
PAGES = build_national.pages()


class HempFederalTest(unittest.TestCase):
    def test_page_exists_with_dates_and_sources(self):
        self.assertIn(hemp_federal.NAME, PAGES)
        text = PAGES[hemp_federal.NAME]
        self.assertEqual(text.count('<h1>'), 1)
        for when in ('November 12, 2025', 'September 2, 2026', 'November 12, 2026', 'December 11, 2026'):
            self.assertIn(when, text)
        self.assertIn('0.4 mg', text)
        for s in DATA['sources']:
            self.assertEqual(s['kind'], 'primary', s['id'])
            self.assertRegex(s['checked'], r'^\d{4}-\d{2}-\d{2}$')
            self.assertIn(build_national.esc(s['url']), text, f'{s["id"]} is never cited')
        # every [n] marker points at a listed source
        listed = set(re.findall(r'<li id="hsrc-(\d+)"', text))
        self.assertTrue(listed)
        self.assertEqual(set(re.findall(r'href="#hsrc-(\d+)"', text)), listed)

    def test_every_cited_id_is_defined(self):
        ids = {s['id'] for s in DATA['sources']}
        for part in ('summary', 'timeline', 'changes', 'products', 'buyers', 'sellers'):
            for item in DATA[part]:
                self.assertLessEqual(set(item['source_ids']), ids, f'{part}: {item}')

    def test_page_links_every_state_and_every_state_links_back(self):
        text = PAGES[hemp_federal.NAME]
        line = build_national.esc(DATA['state_line'])
        for name in PERM['jurisdictions'].values():
            page = build_national.slug(name) + '.html'
            self.assertIn(f'href="{page}#law"', text)
            state = PAGES[page]
            self.assertEqual(state.count('data-fedhemp'), 1, page)
            self.assertIn(f'<a href="{hemp_federal.NAME}">{line}</a>', state)
            # in the law section, not a banner at the top of the page
            self.assertLess(state.index('id="law"'), state.index('data-fedhemp'), page)

    def test_listed_in_nav_and_linked_from_home_and_101(self):
        self.assertIn(f'href="{hemp_federal.NAME}"', PAGES['index.html'])
        self.assertIn(f'href="{hemp_federal.NAME}"', PAGES['learn.html'])
        # the footer list of national pages appears on every page built with the shared shell
        self.assertIn(f'<li><a href="{hemp_federal.NAME}">Federal hemp rules</a></li>', PAGES['help.html'])


if __name__ == '__main__':
    unittest.main()
