"""Country key-fact sheets come only from official sources and every fact reaches its country page."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build_national  # noqa: E402
import validate_world_factsheets  # noqa: E402

FACTS = json.loads((ROOT / 'data/world-factsheets.json').read_text(encoding='utf-8'))
WORLD = json.loads((ROOT / 'data/world-permissions.json').read_text(encoding='utf-8'))
PAGES = build_national.pages()


class FactSheetTest(unittest.TestCase):
    def test_data_validates(self):
        validate_world_factsheets.validate(FACTS, WORLD)

    def test_only_official_kinds_are_accepted(self):
        bad = json.loads(json.dumps(FACTS))
        bad['sources'][0]['kind'] = 'news'
        with self.assertRaises(AssertionError):
            validate_world_factsheets.validate(bad, WORLD)

    def test_an_uncited_fact_is_rejected(self):
        bad = json.loads(json.dumps(FACTS))
        code = next(iter(bad['countries']))
        key = next(iter(bad['countries'][code]['facts']))
        bad['countries'][code]['facts'][key]['source_ids'] = []
        with self.assertRaises(AssertionError):
            validate_world_factsheets.validate(bad, WORLD)

    def test_every_fact_and_law_is_on_its_country_page_with_its_source(self):
        sources = {s['id']: s for s in FACTS['sources']}
        labels = {f['id']: f['label'] for f in FACTS['fields']}
        for code, fs in FACTS['countries'].items():
            page = WORLD['countries'][code]['page']
            text = PAGES[page]
            self.assertIn('id="key-facts"', text, page)
            if fs['law']:
                self.assertIn(build_national.esc(fs['law']['name']), text, page)
            for key, fact in fs['facts'].items():
                self.assertIn(f'<th scope="row">{build_national.esc(labels[key])}</th>', text, f'{page} {key}')
                self.assertIn(build_national.esc(fact['text']), text, f'{page} {key}')
                for sid in fact['source_ids']:
                    self.assertIn(f'href="{build_national.esc(sources[sid]["url"])}"', text, f'{page} {sid}')

    def test_countries_without_a_sheet_have_no_key_facts_section(self):
        for code, c in WORLD['countries'].items():
            if code not in FACTS['countries']:
                self.assertNotIn('id="key-facts"', PAGES[c['page']], c['page'])

    def test_source_ids_never_collide_with_other_world_datasets(self):
        ids = {s['id'] for s in FACTS['sources']}
        for name in ('world-permissions', 'world-heritage', 'world-where-to-buy', 'world-coffeeshops-nl', 'world-starter', 'state-permissions'):
            other = json.loads((ROOT / f'data/{name}.json').read_text(encoding='utf-8'))
            self.assertFalse(ids & {s['id'] for s in other['sources']}, name)

    def test_key_facts_table_is_accessible(self):
        for code in FACTS['countries']:
            text = PAGES[WORLD['countries'][code]['page']]
            block = text[text.index('id="key-facts"'):]
            block = block[:block.index('</table>')]
            self.assertIn('<th scope="col">Topic</th>', block)
            self.assertRegex(block, r'role="region" aria-label="Key facts for [^"]+" tabindex="0"')
            self.assertFalse(re.search(r'<h[34]', block), 'no skipped heading levels inside the table block')


if __name__ == '__main__':
    unittest.main()
