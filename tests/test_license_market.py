"""License marketplace (license_market.py): nothing publishes without the holder's confirmation, private numbers stay out of
the public file, no price or pay link shows while paid is off, and every transfer page cites a source for each claim."""
import copy
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import build_national as nat  # noqa: E402
import license_market as lm  # noqa: E402

DATA = json.loads(lm.MARKET_FILE.read_text(encoding='utf-8'))
CHECKS = lm.check_data()
NAMES = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))['jurisdictions']
RULES = lm.load_rules()
PAGES = lm.pages(nat)
MICRO = next(r for r in CHECKS['MN']['rows'] if r[3] == 'Microbusiness')


def sale(**over):
    x = {'id': 'test-mn-1', 'kind': 'sale', 'status': 'live', 'states': ['MN'], 'types': ['micro'], 'headline': 'Test <b>micro</b>', 'body': 'Line one\nLine two',
         'price': 25000, 'license_number': MICRO[0], 'business_name': MICRO[1], 'stage': 'unbuilt', 'includes': ['company'], 'social_equity': 'yes',
         'contact': {'name': 'A Tester', 'role': 'License holder or owner', 'email': 'seller@example.com'}, 'posted_on': '2026-12-22', 'confirmed_on': '2026-12-22', 'until': '2027-02-20',
         'checks': {'state_list': {'list': 'OCM list', 'url': 'https://mn.gov/ocm/', 'status': 'Listed', 'checked_on': '2026-12-22', 'in_our_copy': True},
                    'holder': {'on': '2026-12-22', 'how': 'by email to the address the state publishes'}}}
    x.update(over)
    return x


def with_listing(*xs):
    d = copy.deepcopy(DATA)
    d['listings'] = list(xs)
    return d


class LicenseMarket(unittest.TestCase):
    def test_the_real_file_is_sound_and_holds_no_test_listing(self):
        self.assertEqual(lm.check_market(DATA), [])
        self.assertFalse([x for x in DATA['listings'] if 'test' in x['id'] or 'example.com' in json.dumps(x)])

    def test_a_good_listing_passes(self):
        self.assertEqual(lm.check_market(with_listing(sale())), [])

    def test_no_listing_without_the_holder_or_the_state_list(self):
        for gone in ('holder', 'state_list'):
            x = sale()
            del x['checks'][gone]
            self.assertTrue(lm.check_market(with_listing(x)), gone)

    def test_a_broker_needs_the_holders_authority(self):
        x = sale()
        x['contact']['role'] = 'Broker'
        self.assertTrue(lm.check_market(with_listing(x)))
        x['checks']['broker'] = {'authority_on': '2026-12-22'}
        self.assertEqual(lm.check_market(with_listing(x)), [])

    def test_a_private_listing_never_carries_its_name_or_number(self):
        self.assertTrue(lm.check_market(with_listing(sale(confidential=True))))
        x = sale(confidential=True)
        del x['license_number'], x['business_name']
        self.assertEqual(lm.check_market(with_listing(x)), [])
        page = lm.listing_page(nat, NAMES, x, RULES, DATA)
        self.assertIn('kept private at the seller’s request', page)
        self.assertNotIn(MICRO[0], page)

    def test_listings_end_after_the_set_days(self):
        self.assertTrue(lm.check_market(with_listing(sale(until='2027-03-20'))))

    def test_a_license_that_goes_inactive_or_leaves_the_list_takes_the_listing_down(self):
        self.assertEqual(len(lm.live(with_listing(sale()), CHECKS)), 1)
        checks = copy.deepcopy({'MN': CHECKS['MN']})
        for r in checks['MN']['rows']:
            if r[0] == MICRO[0]:
                r[5] = 0
        self.assertEqual(lm.live(with_listing(sale()), checks), [])
        checks['MN']['rows'] = [r for r in checks['MN']['rows'] if r[0] != MICRO[0]]
        self.assertEqual(lm.live(with_listing(sale()), checks), [])

    def test_the_posters_words_are_escaped_and_whole(self):
        page = lm.listing_page(nat, NAMES, sale(), RULES, DATA)
        self.assertIn('Test &lt;b&gt;micro&lt;/b&gt;', page)
        self.assertIn('<p>Line one</p><p>Line two</p>', page)
        self.assertIn('mailto:seller@example.com', page)

    def test_paid_is_off_and_shows_nothing(self):
        self.assertFalse(DATA['paid']['on'])
        for name in (lm.MARKET, lm.POST, lm.HOW, lm.BROKERS, lm.LOOKUP):
            self.assertNotIn('Optional extras', PAGES[name])
            self.assertIsNone(re.search(r'\$\d+ ?(/|a|per) ?month|stripe\.com|paypal|zeffy\.com/en-US/ticketing', PAGES[name], re.I), name)
        d = copy.deepcopy(DATA)
        d['paid']['plans'] = [{'name': 'X', 'price': '$1'}]
        self.assertTrue(lm.check_market(d))
        d['paid'].update(on=True, plans=[{'name': 'Broker profile', 'price': '$1', 'what': 'Test', 'pay_url': 'https://example.com/pay'}])
        self.assertEqual(lm.check_market(d), [])
        self.assertIn('Not offered for listings in CA, FL, IL, MN, NV', lm.paid_block(nat, d))

    def test_brokers_appear_only_after_accepting(self):
        d = copy.deepcopy(DATA)
        d['brokers'] = [{'id': 'b', 'name': 'B', 'states': ['MN'], 'about': 'x', 'url': 'https://example.com'}]
        self.assertTrue(lm.check_market(d))

    def test_every_transfer_claim_has_a_listed_source(self):
        for code, d in RULES.items():
            ids = {s['id'] for s in d['sources']}
            self.assertEqual(len(ids), len(d['sources']), code)
            self.assertIn(d['transferable'], lm.VERDICT, code)
            self.assertLessEqual(len(d['headline']), 200, code)
            for s in d['sources']:
                self.assertTrue(s['url'].startswith('https://') and s['quote'] and s['kind'] in lm.KIND_WORD, f'{code} {s["id"]}')
            for key in ('facts', 'limits', 'by_type', 'fees', 'timeline', 'ownership_caps'):
                for x in d[key]:
                    self.assertTrue(x['src'] and set(x['src']) <= ids, f'{code} {key}: {x["text"][:60]}')
            page = PAGES[lm.rules_page_name(nat, NAMES[code])]
            for n in set(re.findall(r'href="#src-(\d+)"', page)):
                self.assertIn(f'id="src-{n}"', page)

    def test_minnesota_flags_come_from_the_states_own_record(self):
        F = {f: i for i, f in enumerate(lm.CHECK_FIELDS)}
        hemp = [r for r in CHECKS['MN']['rows'] if r[F['type']].startswith('LPHE')]
        self.assertTrue(hemp and all(r[F['flags']] == ['mn-hemp'] for r in hemp))
        se = [r for r in CHECKS['MN']['rows'] if 'mn-se' in r[F['flags']]]
        self.assertTrue(se)
        for r in se:
            self.assertEqual(r[F['until']], lm.add_years(r[F['issued']], 3))
        self.assertEqual(lm.add_years('2024-02-29', 3), '2027-02-28')

    def test_check_data_holds_licenses_only_and_is_committed(self):
        for code, d in CHECKS.items():
            self.assertEqual(json.loads((lm.CHECK / f'{code}.json').read_text(encoding='utf-8')), d, f'{code} requires rebuild (python build_national.py)')
            self.assertFalse([r for r in d['rows'] if 'Physician' in r[3] or 'exempt organization' in r[3]], code)
        self.assertGreater(len(CHECKS['OH']['rows']), 200)

    def test_pages_have_one_h1_a_counter_and_working_links(self):
        everything = set(PAGES) | {p.name for p in (ROOT / 'national').glob('*.html')}
        for name, text in PAGES.items():
            self.assertEqual(text.count('<h1'), 1, name)
            self.assertIn('assets/analytics.js', text)
            for href in re.findall(r'href="([a-z0-9-]+\.html)', text):
                self.assertIn(href, everything, f'{name} links {href}')
            labels = set(re.findall(r'<label for="([^"]+)"', text))
            for fid in re.findall(r'<(?:select|textarea|input type="(?:text|email|tel|url|search)")[^>]* id="([^"]+)"', text):
                self.assertIn(fid, labels, f'{name}: {fid} has no label')

    def test_no_first_or_only_claim(self):
        for name, text in PAGES.items():
            self.assertIsNone(re.search(r'\b(only|first) (verified|cannabis license) (site|marketplace)', text, re.I), name)

    def test_every_icon_has_a_size(self):
        """An icon with no width fills the page on a phone."""
        for name, page in PAGES.items():
            main = re.sub(r'<style.*?</style>', '', page, flags=re.S).split('<main', 1)[1].split('</main', 1)[0]
            self.assertEqual([x for x in re.findall(r'<svg[^>]*>', main) if ' width=' not in x], [], name)


if __name__ == '__main__':
    unittest.main()
