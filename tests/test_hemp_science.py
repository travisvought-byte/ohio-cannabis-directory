"""Non-intoxicating hemp and cannabinoids (owner direction, December 8, 2026): national/hemp-science.html exists, every
claim and program names a source read on a stated date, raw THCA carries the heat warning, Ohio comes first, nothing
sells product, and every state page's hemp section links to its own programs."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import build_national  # noqa: E402
import hemp_science  # noqa: E402

PERM = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))
DATA = json.loads((ROOT / 'data/hemp-science.json').read_text(encoding='utf-8'))
PAGES = build_national.pages()
TEXT = PAGES[hemp_science.NAME]
DATE = r'^\d{4}-\d{2}-\d{2}$'


class HempScienceTest(unittest.TestCase):
    def test_page_exists_and_is_linked(self):
        self.assertEqual(TEXT.count('<h1>'), 1)
        for name in ('learn.html', 'hemp.html', 'index.html'):
            self.assertIn(f'href="{hemp_science.NAME}"', PAGES[name], name)

    def test_every_source_is_dated_and_cited(self):
        ids = {s['id'] for s in DATA['sources']}
        self.assertEqual(len(ids), len(DATA['sources']), 'duplicate source id')
        for s in DATA['sources']:
            self.assertIn(s['kind'], ('primary', 'government', 'crs', 'peer-reviewed'), s['id'])
            self.assertRegex(s['checked'], DATE, s['id'])
            self.assertTrue(s['url'].startswith('https://'), s['id'])
        cited = set()
        for part in ('flow', 'decarboxylation', 'line', 'research_rules', 'cannabinoids'):
            for it in DATA[part]:
                self.assertTrue(it['source_ids'], f'{part}: {it.get("id") or it.get("title")} has no source')
                cited.update(it['source_ids'])
        cited.update(DATA['short_answer']['source_ids'])
        self.assertLessEqual(cited, ids)
        for sid in cited:
            self.assertIn(build_national.esc(next(s['url'] for s in DATA['sources'] if s['id'] == sid)), TEXT, sid)
        listed = set(re.findall(r'<li id="ssrc-(\d+)"', TEXT))
        self.assertEqual(set(re.findall(r'href="#ssrc-(\d+)"', TEXT)), listed)

    def test_raw_thca_warns_about_heat(self):
        thca = next(c for c in DATA['cannabinoids'] if c['abbr'] == 'THCA')
        self.assertEqual(thca['intoxicating'], 'no-raw-but-yes-when-heated')
        self.assertRegex((thca['text'] + ' ' + thca.get('cautions', '')).lower(), r'heat')
        for c in DATA['cannabinoids']:
            self.assertIn(c['intoxicating'], hemp_science.HIGH, c['id'])
        self.assertTrue(any(c['abbr'] == 'CBD' and c['intoxicating'] == 'no' for c in DATA['cannabinoids']))

    def test_programs_are_sourced_and_complete(self):
        ids = set()
        for p in DATA['programs']:
            self.assertNotIn(p['id'], ids, 'duplicate program id')
            ids.add(p['id'])
            self.assertIn(p['type'], hemp_science.TYPES, p['id'])
            self.assertIn(p['status'], hemp_science.STATUS, p['id'])
            self.assertTrue(p['focus'], p['id'])
            for f in p['focus']:
                self.assertIn(f, hemp_science.FOCUS, p['id'])
            self.assertTrue(p['url'].startswith(('https://', 'http://')), p['id'])
            self.assertRegex(p['checked'], DATE, p['id'])
            self.assertTrue(p['summary'] and p['publisher'] and p['org'], p['id'])
            self.assertTrue(p['state'] == 'US' or p['state'] in PERM['jurisdictions'], p['id'])
            self.assertNotRegex(p.get('email', ''), r'^[a-z]+\.[a-z]+@', f'{p["id"]}: looks like a personal email')
            if p['status'] != 'ended':
                self.assertIn(f'id="p-{p["id"]}"', TEXT)
        self.assertGreaterEqual(len(hemp_science.live(DATA)), 100, 'significant coverage means at least 100 current programs')

    def test_ohio_first_then_national(self):
        groups = re.findall(r'<section class="hstate" id="hp-([a-z]{2})"', TEXT)
        self.assertEqual(groups[:2], ['oh', 'us'])
        self.assertIn('Heart of America', TEXT)
        self.assertNotIn('Heart of It All', TEXT)

    def test_positions_are_dated_and_side_by_side(self):
        self.assertGreaterEqual(len(DATA['positions']), 3)
        segments = {p['segment'] for p in DATA['positions']}
        self.assertGreaterEqual(len(segments), 2, 'more than one side of the industry')
        for p in DATA['positions']:
            self.assertIn(p['segment'], hemp_science.SEGMENTS)
            self.assertRegex(p['checked'], DATE)
            self.assertIn(build_national.esc(p['url']), TEXT)

    def test_every_state_page_links_its_programs(self):
        groups = hemp_science.by_state(DATA)
        for code, name in PERM['jurisdictions'].items():
            page = PAGES[build_national.slug(name) + '.html']
            if code in groups:
                self.assertIn(f'href="{hemp_science.NAME}#hp-{code.lower()}"', page, name)
            else:
                self.assertIn(f'href="{hemp_science.NAME}#programs"', page, name)

    def test_filters_have_labels(self):
        for fid in ('hp-state', 'hp-type', 'hp-focus', 'hp-search'):
            self.assertIn(f'<label for="{fid}">', TEXT)
            self.assertIn(f'id="{fid}"', TEXT)
        self.assertIn('aria-live="polite"', TEXT)


if __name__ == '__main__':
    unittest.main()
