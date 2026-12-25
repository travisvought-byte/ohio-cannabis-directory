"""The-reefer.com compliance hub (owner direction, December 18, 2026): data checks and built pages."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build_national as nat  # noqa: E402
import compliance_hub as ch  # noqa: E402


class ComplianceHub(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = ch.pages(nat)
        cls.states = ch.load_states()
        cls.hemp = ch.load_hemp()

    def test_every_state_file_passes(self):
        for code in self.states:
            self.assertEqual(ch.check_state(ch.DATA / 'states' / f'{code}.json'), [], code)

    def test_every_state_has_a_page_linked_from_the_hub(self):
        hub = self.pages[ch.HUB]
        for d in self.states.values():
            name = ch.state_page_name(nat, d['name'])
            self.assertIn(name, self.pages)
            self.assertIn(f'href="{name}"', hub)

    def test_every_hemp_file_passes_and_has_its_own_labeled_page(self):
        hub = self.pages[ch.HUB]
        for code, d in self.hemp.items():
            self.assertEqual(ch.check_state(ch.DATA / 'hemp' / f'{code}.json'), [], code)
            name = ch.hemp_page_name(nat, d['name'])
            self.assertIn(f'href="{name}"', hub)
            page = self.pages[name]
            self.assertIn('This is a guide to hemp, not cannabis.', page)
            self.assertIn(nat.esc(d['cannabis_status']['plain']), page)
            self.assertNotIn('cannabis-licenses-for-sale.html?state=', page)
            if code in self.states:  # both guides point at each other
                self.assertIn(f'href="{ch.state_page_name(nat, d["name"])}"', page)
                self.assertIn(f'href="{name}"', self.pages[ch.state_page_name(nat, d['name'])])

    def test_every_state_is_covered(self):
        perm = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))['jurisdictions']
        self.assertEqual(set(self.states) | set(self.hemp), set(perm))
        self.assertIn('Every state and DC', self.pages[ch.HUB])
        self.assertNotIn('no licensed cannabis market yet', self.pages[ch.HUB])

    def test_hemp_documents_say_hemp_and_fill_every_blank(self):
        docs = {n: t for n, t in self.pages.items() if '-hemp-' in n and n.endswith('-policy.html')}
        self.assertTrue(docs)
        for name, text in docs.items():
            doc = text[text.index('<article id="doc"'):text.index('</article>')]
            self.assertIsNone(re.search(r'\{[a-z_]+\}', doc), name)
            self.assertIsNone(re.search(r'hemp (or|and) hemp(?! products| product| extract| ingredients| plants| seed)', doc), name)
            self.assertNotIn('track-and-trace system', doc, name)
            self.assertNotIn('hemp hemp', text, name)

    def test_every_guide_offers_its_full_set(self):
        for d in [*self.states.values(), *self.hemp.values()]:
            page = self.pages[ch.guide_name(nat, d)]
            data = json.loads(re.search(r'id="set-data">(.*?)</script>', page).group(1))
            self.assertTrue(data['types'], d['name'])
            for _, href in data['docs']:
                self.assertIn(href, self.pages)

    def test_pages_have_counter_and_one_h1(self):
        for name, text in self.pages.items():
            self.assertIn('assets/analytics.js', text, name)
            self.assertEqual(text.count('<h1'), 1, name)

    def test_templates_use_only_known_fill_ins(self):
        pols, srcs = ch.load_templates()
        self.assertEqual(len({p['id'] for p in pols}), len(pols))
        self.assertTrue(set(ch.POLICIES) | set(ch.HEMP_POLICIES) >= {p['id'] for p in pols})
        for p in pols:
            for sid in p.get('source_ids', []):
                self.assertIn(sid, srcs, p['id'])

    def test_no_review_price_until_owner_picks(self):
        hub = json.loads((ch.DATA / 'hub.json').read_text())
        if hub['review']['price'] is None:
            self.assertIn('email for a quote', self.pages[ch.HUB])

    def test_builder_carries_every_state(self):
        data = ch.builder_data(self.states, ch.load_hub())
        self.assertEqual(set(data['states']), set(self.states))
        self.assertEqual(set(data['hemp']), set(self.hemp))


if __name__ == '__main__':
    unittest.main()
