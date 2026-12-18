"""The-reefer.com compliance hub (owner direction, December 18, 2026): data checks and built pages."""
import json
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

    def test_every_state_file_passes(self):
        for code in self.states:
            self.assertEqual(ch.check_state(ch.DATA / 'states' / f'{code}.json'), [], code)

    def test_every_state_has_a_page_linked_from_the_hub(self):
        hub = self.pages[ch.HUB]
        for d in self.states.values():
            name = ch.state_page_name(nat, d['name'])
            self.assertIn(name, self.pages)
            self.assertIn(f'href="{name}"', hub)

    def test_pages_have_counter_and_one_h1(self):
        for name, text in self.pages.items():
            self.assertIn('assets/analytics.js', text, name)
            self.assertEqual(text.count('<h1'), 1, name)

    def test_templates_use_only_known_fill_ins(self):
        pols, srcs = ch.load_templates()
        self.assertEqual(len({p['id'] for p in pols}), len(pols))
        self.assertTrue(set(ch.POLICIES) >= {p['id'] for p in pols})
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


if __name__ == '__main__':
    unittest.main()
