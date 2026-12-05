"""Guides for veterans, gun owners and parents (owner direction, November 30, 2026) and for cannabis workers buying a
home (owner direction, December 5, 2026): each page exists once, cites dated sources (official ones, plus labeled lender
pages and news reports on the home loans guide), shows the federal law card word for word instead of restating the
scheduling status, links the sister guides it should, carries no banner at the top, and every state page and the help
page link every guide."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import audience_guides  # noqa: E402
import build_national  # noqa: E402

PERM = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))
DATA = json.loads((ROOT / 'data/audience-guides.json').read_text(encoding='utf-8'))
PAGES = build_national.pages()
GUIDES = {g['name']: g for g in DATA['guides']}
OFFICIAL = ('va.gov', 'opm.gov', 'dni.gov', 'atf.gov', 'federalregister.gov', 'govinfo.gov', 'supremecourt.gov', 'cdc.gov',
            'poison.org', 'childwelfare.gov', 'fanniemae.com', 'house.gov', 'senate.gov', 'ohio.gov')
# Lender rules are published by lenders, not agencies, so only the home loans guide may cite lender pages and news
# reports, and each is labeled with its kind in the Sources list.
LABELED = {'secondary': 'secondary source (news report or summary)', 'lender': 'lender’s own page'}
LABELED_OK_ON = {'cannabis-home-loans.html'}
SISTER = {
    'cannabis-veterans.html': ('https://guide.vethomeguard.org/', 'https://guide.vethomeguard.org/va-claims-appeals.html'),
    'cannabis-guns.html': (),
    'cannabis-parents.html': ('https://abuseofoffice.org/family-court/', 'https://www.yogamomtalk.com/'),
    'cannabis-home-loans.html': ('https://ohioweed.org/advocacy.html', 'https://guide.vethomeguard.org/'),
}


def main_part(text):
    return text[text.index('<main'):text.index('</main>')]


class AudienceGuidesTest(unittest.TestCase):
    def test_each_page_has_one_h1_and_numbered_sources(self):
        self.assertEqual(sorted(GUIDES), sorted(SISTER))
        for name in GUIDES:
            self.assertIn(name, PAGES)
            text = PAGES[name]
            self.assertEqual(text.count('<h1>'), 1, name)
            listed = set(re.findall(r'<li id="agsrc-(\d+)"', text))
            self.assertTrue(listed, name)
            self.assertEqual(set(re.findall(r'href="#agsrc-(\d+)"', text)), listed, name)
            self.assertIn('id="sources"', text)
            as_of = GUIDES[name].get('as_of', DATA['as_of'])
            self.assertIn(f'Checked {build_national.long_date(as_of)} ', text, name)

    def test_sources_are_official_dated_and_each_one_is_cited(self):
        cited = ''.join(PAGES[n] for n in GUIDES)
        cited_by = {n: {sid for sec in g['sections'] for part in sec.get('items', []) + [sec[k] for k in ('note',) if k in sec]
                        for sid in part['source_ids']} | set(g['answer']['source_ids']) for n, g in GUIDES.items()}
        for s in DATA['sources']:
            pages = {n for n, ids in cited_by.items() if s['id'] in ids}
            self.assertTrue(pages, f'{s["id"]} is never cited')
            self.assertEqual({GUIDES[n].get('as_of', DATA['as_of']) for n in pages}, {s['checked']}, s['id'])
            self.assertIn(build_national.esc(s['url']), cited, f'{s["id"]} is never cited')
            if s['kind'] == 'primary':
                host = re.match(r'https://([^/]+)/', s['url']).group(1)
                self.assertTrue(any(host == d or host.endswith('.' + d) for d in OFFICIAL), f'{s["id"]}: {host} is not an official source')
            else:
                self.assertIn(s['kind'], LABELED, s['id'])
                self.assertLessEqual(pages, LABELED_OK_ON, f'{s["id"]}: only the home loans guide cites lender pages or news')
                for n in pages:
                    self.assertIn(f'{build_national.esc(s["publisher"])} · {build_national.esc(LABELED[s["kind"]])}', PAGES[n], s['id'])

    def test_every_cited_id_is_defined(self):
        ids = {s['id'] for s in DATA['sources']}
        for g in DATA['guides']:
            self.assertLessEqual(set(g['answer']['source_ids']), ids, g['name'])
            for sec in g['sections']:
                for part in sec.get('items', []) + [sec[k] for k in ('note', 'callout') if k in sec]:
                    self.assertLessEqual(set(part['source_ids']), ids, f'{g["name"]} {sec["id"]}')

    def test_federal_status_is_the_federal_law_card_word_for_word(self):
        card = next(i for i in PERM['national'] if i['id'] == audience_guides.FEDERAL_ITEM)
        for name in ('cannabis-veterans.html', 'cannabis-guns.html', 'cannabis-home-loans.html'):
            text = PAGES[name]
            self.assertEqual(text.count(f'data-federal="{card["id"]}"'), 1, name)
            self.assertIn(build_national.esc(card['text']), text, name)
            for sid in card['source_ids']:
                url = next(s['url'] for s in PERM['sources'] if s['id'] == sid)
                self.assertIn(build_national.esc(url), text, f'{name}: {sid}')
        # the same card is on the help page, so the two never drift apart
        self.assertIn(build_national.esc(card['text']), PAGES['help.html'])

    def test_key_facts_are_on_the_pages(self):
        vets, guns, parents = (PAGES[n] for n in ('cannabis-veterans.html', 'cannabis-guns.html', 'cannabis-parents.html'))
        self.assertIn('VA clinicians may not recommend medical marijuana.', vets)
        self.assertIn('will not be denied VA benefits because of marijuana use', vets)
        self.assertIn('Question 21.f', guns)
        self.assertIn('United States v. Hemani', guns)
        self.assertIn('June 18, 2026', guns)
        self.assertIn('href="tel:+18002221222"', parents)
        self.assertIn('1-800-222-1222', parents)
        loans = PAGES['cannabis-home-loans.html']
        self.assertIn('shall be considered in the same manner as any other legal income', loans)
        for fact in ('S.4942', 'H.R.9471', 'Certificate of Eligibility', 'not endorsements', 'It has not passed.'):
            self.assertIn(fact, loans)
        self.assertIn('href="cannabis-home-loans.html"', vets)  # the veterans guide points to it

    def test_sister_sites_linked_and_no_banner_at_the_top(self):
        for name, links in SISTER.items():
            text = PAGES[name]
            for url in links:
                self.assertIn(f'href="{url}"', text, f'{name} does not link {url}')
            body = main_part(text)
            # the page opens with its breadcrumbs and title; nothing sits above the h1
            self.assertLess(body.index('<h1>'), body.index('class="lede for-you"'), name)
            self.assertNotIn('class="banner', body[:body.index('<h1>')], name)
            self.assertEqual(body[:body.index('<h1>')].count('<p'), 1, name)  # only the breadcrumbs
            # the other two guides are linked from each one
            for other in GUIDES:
                if other != name:
                    self.assertIn(f'href="{other}"', text, f'{name} -> {other}')

    def test_every_state_links_every_guide_from_its_law_section(self):
        for state in PERM['jurisdictions'].values():
            page = build_national.slug(state) + '.html'
            text = PAGES[page]
            self.assertEqual(text.count('data-audience'), 1, page)
            line_at = text.index('data-audience')
            self.assertLess(text.index('id="law"'), line_at, page)  # in the law section, not a banner
            line = text[line_at:text.index('</p>', line_at)]
            for name in GUIDES:
                self.assertIn(f'href="{name}"', line, page)

    def test_linked_from_home_help_and_footer(self):
        for name in GUIDES:
            self.assertIn(f'href="{name}"', PAGES['index.html'], f'home does not link {name}')
            self.assertIn(f'href="{name}"', PAGES['help.html'], f'help does not link {name}')
            self.assertIn(f'<li><a href="{name}">{build_national.esc(GUIDES[name]["short"])}</a></li>', PAGES['hemp.html'], f'footer: {name}')
        self.assertIn('id="guides-for-you"', PAGES['help.html'])


if __name__ == '__main__':
    unittest.main()
