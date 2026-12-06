"""State hemp THC rules (owner direction, November 30, 2026): every state and DC has a row, every confirmed row has an
official source and a check date, every state page carries the section inside its law section with the federal note
linking hemp.html, and the federal page carries the sortable, filterable table."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build_national  # noqa: E402
import state_hemp  # noqa: E402

PERM = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))
DATA = state_hemp.load()
PAGES = build_national.pages()
DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


class StateHempDataTest(unittest.TestCase):
    def test_every_state_and_dc_present(self):
        self.assertEqual(set(DATA['states']), set(PERM['jurisdictions']))
        self.assertEqual(len(DATA['states']), 51)

    def test_statuses_are_known(self):
        self.assertEqual(set(DATA['statuses']), set(state_hemp.ORDER))
        for code, row in DATA['states'].items():
            self.assertIn(row['status'], state_hemp.ORDER, code)
            if row['min_age'] is not None:
                self.assertIn(row['min_age'], (18, 19, 21), code)

    def test_confirmed_rows_have_source_and_checked_date(self):
        for code, row in DATA['states'].items():
            if row['status'] == 'not-confirmed':
                continue
            self.assertRegex(row['checked'] or '', DATE, code)
            self.assertTrue(row['summary'].strip(), code)
            self.assertTrue(row['law'].strip(), code)
            self.assertTrue(row['sources'], f'{code} has no source')
            for s in row['sources']:
                self.assertTrue(s['url'].startswith('https://'), f'{code}: {s["url"]}')
                self.assertTrue(s['title'] and s['publisher'], code)
            if row['agency_url']:
                self.assertTrue(row['agency_url'].startswith('https://'), code)
            # one or two sentences, plain language
            self.assertLessEqual(len(re.findall(r'[.!?](?:\s|$)', row['summary'])), 3, code)

    def test_unconfirmed_rows_leave_summary_blank(self):
        for code, row in DATA['states'].items():
            if row['status'] == 'not-confirmed':
                self.assertEqual(row['summary'], '', code)
                self.assertFalse(row['sources'], code)
                self.assertIsNone(row['min_age'], code)


class StateHempPagesTest(unittest.TestCase):
    def test_every_state_page_has_the_section_in_its_law_section(self):
        for code, name in PERM['jurisdictions'].items():
            page = PAGES[build_national.slug(name) + '.html']
            self.assertEqual(page.count('data-state-hemp='), 1, name)
            start = page.index('data-state-hemp=')
            self.assertLess(page.index('id="law"'), start, name)
            section = page[start:page.index('</section>', start)]
            self.assertIn('<h3 id="hemp-rules-h">', section)
            self.assertIn('href="hemp.html"', section, name)
            self.assertIn('December 11, 2026', section, name)
            self.assertIn(DATA['statuses'][DATA['states'][code]['status']]['label'], section, name)
            for s in DATA['states'][code]['sources']:
                self.assertIn(build_national.esc(s['url']), section, name)

    def test_symbols_are_hidden_and_labelled(self):
        page = PAGES['ohio.html']
        self.assertRegex(page, r'<span class="hpill [a-z]+" data-hemp-status="[a-z-]+"><span aria-hidden="true">[^<]+</span> [A-Z]')

    def test_federal_page_table(self):
        text = PAGES['hemp.html']
        self.assertIn('href="#state-rules"', text)
        self.assertEqual(text.count('id="hs-table"'), 1)
        table = text[text.index('id="hs-table"'):text.index('</table>', text.index('id="hs-table"'))]
        self.assertIn('<caption', table)
        self.assertEqual(len(re.findall(r'<tr data-status=', table)), 51)
        self.assertEqual(len(re.findall(r'<th scope="row"', table)), 51)
        self.assertEqual(len(re.findall(r'<th scope="col"', table)), 6)
        self.assertIn('aria-sort="ascending"', table)
        self.assertIn('<label for="hs-filter">', text)
        self.assertIn('<label for="hs-search">', text)
        self.assertIn('aria-live="polite"', text)
        unconfirmed = sum(1 for r in DATA['states'].values() if r['status'] == 'not-confirmed')
        if unconfirmed:
            self.assertIn(f'{51 - unconfirmed} of 51 are confirmed so far', text)
        else:
            self.assertIn('All 51 are confirmed from an official source.', text)
        for name in PERM['jurisdictions'].values():
            self.assertIn(f'href="{build_national.slug(name)}.html#hemp-rules"', table)
        # heading order: the table section is an h2 under the page's single h1
        self.assertEqual(text.count('<h1>'), 1)
        self.assertRegex(text, r'<h2 id="state-rules"')


if __name__ == '__main__':
    unittest.main()
