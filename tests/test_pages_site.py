"""The published site: national pages at the root of the-reefer.com, Ohio pages forwarded."""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

import build_pages_site  # noqa: E402


class PagesSiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.result = build_pages_site.build(Path(cls.temp.name) / 'site')
        cls.out = cls.result['out']

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def read(self, name):
        return (self.out / name).read_text(encoding='utf-8')

    def test_home_is_the_national_page_on_the_new_domain(self):
        home = self.read('index.html')
        self.assertIn('<link rel="canonical" href="https://the-reefer.com/">', home)
        self.assertNotIn('noindex', home)
        self.assertIn('href="ohio.html"', home)
        self.assertEqual(self.read('CNAME').strip(), 'the-reefer.com')

    def test_missing_page_looks_like_the_site_and_works_at_any_depth(self):
        import re
        page = self.read('404.html')
        self.assertIn('noindex', page)
        self.assertNotIn('rel="canonical"', page)
        self.assertIn('That page washed overboard.', page)
        for landmark in ('<header class="site">', '<main id="main-content">', '<footer class="site">', 'aria-label="Primary"', 'class="a11y-skip"'):
            self.assertIn(landmark, page)
        for href in ('/#map', '/medical.html', '/#compare', '/world.html', 'https://ohioweed.org/'):
            self.assertIn(f'class="task" href="{href}"', page)
        self.assertIn('href="/assets/the-reefer/favicon-64.png"', page)
        # Served at any missing path, so nothing may be relative to the page's own folder.
        relative = [m for m in re.findall(r'(?:href|src|srcset)="([^"]*)"', page)
                    if not re.match(r'(https?:|/|#|mailto:)', m)]
        self.assertEqual(relative, [])

    def test_every_state_page_is_at_the_root_and_in_the_sitemap(self):
        sitemap = self.read('sitemap.xml')
        built = sorted(f.name for f in (ROOT / 'national').glob('*.html'))
        self.assertEqual(len(self.result['national']), len(built))  # every page build_national.py made is published (state section, world guides, store pages, starter pages)
        self.assertGreater(len(built), 270)
        for name in self.result['national']:
            self.assertTrue((self.out / name).exists(), name)
            if name != 'index.html':
                self.assertIn(f'https://the-reefer.com/{name}', sitemap)
            self.assertNotIn('href="../', self.read(name))

    def test_ohio_pages_forward_to_ohioweed(self):
        for name in build_pages_site.FORWARD:
            text = self.read(name)
            self.assertIn(f'url=https://ohioweed.org/{name}', text)
            self.assertNotIn(f'https://the-reefer.com/{name}<', self.read('sitemap.xml'))

    def test_other_pages_are_published_as_built(self):
        for name in ('state.html', 'pennsylvania-directory.html'):
            text = self.read(name)
            self.assertNotIn('http-equiv="refresh"', text)
            self.assertIn(f'https://the-reefer.com/{name}', text)

    def test_other_pages_carry_this_sites_name_and_menu(self):
        import re
        for name in ('state.html', 'pennsylvania-directory.html', 'pennsylvania-advocacy.html'):
            text = self.read(name)
            self.assertIn('| The Reefer</title>', text)
            self.assertIn('aria-label="The Reefer home"', text)
            self.assertNotIn('class="vhg-brand"', text)
            self.assertNotIn('knowledge-links site-nav', text)
            block = text[text.index('<div class="reefer-top"'):text.index('</nav></div>')] + text[text.rindex('<footer class="site-footer"'):]
            self.assertIn('<a href="privacy.html">Privacy</a>', block, f'{name} footer links to the privacy page')
            for href in re.findall(r'href="([^"#:?]+\.html)', block):
                self.assertTrue((self.out / href).exists(), f'{name} menu links to missing {href}')

    def test_every_published_page_names_the_other_free_guides(self):
        # Owner direction, November 28, 2026: guides link to each other. Forwarding pages and the Search
        # Console ownership file carry no footer.
        from directory_brand import GUIDES
        expected = [url for key, _, url, _ in GUIDES if key != 'reefer']
        checked = 0
        for path in self.out.rglob('*.html'):
            text = path.read_text(encoding='utf-8')
            if 'http-equiv="refresh"' in text or (path.name.startswith('google') and len(path.name) == 27):
                continue
            self.assertEqual(text.count('<p class="related">More free guides: '), 1, path.relative_to(self.out))
            line = text[text.index('<p class="related">'):text.index('<!--/related-->')]
            self.assertEqual([u for u in expected if f'href="{u}"' in line], expected, path.relative_to(self.out))
            self.assertNotIn('the-reefer.com', line)
            checked += 1
        self.assertGreater(checked, 280)

    def test_home_and_help_send_visitors_to_the_guide_made_for_them(self):
        for name in ('index.html', 'help.html'):
            text = self.read(name)
            block = text[text.index('id="made-for-you"'):]
            block = block[:block.index('</ul>')]
            for who, url in (('Native American, Alaska Native or Indigenous', 'https://ninas-map.com/'),
                             ('A veteran or military family', 'https://guide.vethomeguard.org/'),
                             ('Arrested, jailed or dealing with a court in Ohio', 'https://abuseofoffice.org/rights.html')):
                self.assertIn(f'href="{url}"', block, name)
                self.assertIn(who, block, name)

    def test_no_published_page_names_the_retired_address(self):
        for path in self.out.rglob('*.html'):
            self.assertNotIn('weed.vethomeguard.org', path.read_text(encoding='utf-8'), path.name)

    def test_local_links_on_national_pages_resolve(self):
        import re
        for name in self.result['national']:
            for href in re.findall(r'href="([^"#:?]+\.html)', self.read(name)):
                self.assertTrue((self.out / href).exists(), f'{name} links to missing {href}')

    def test_structured_data_matches_the_page(self):
        import json
        import re
        perm = json.loads((ROOT / 'data/state-permissions.json').read_text(encoding='utf-8'))
        answered = {}
        for a in perm['answers']:
            answered.setdefault(a['state'], set()).add(a['question'])
        questions = {q['id']: q['question'] for q in perm['questions']}
        for name in self.result['national']:
            text = self.read(name)
            blocks = re.findall(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)
            self.assertEqual(len(blocks), 1, name)
            graph = json.loads(blocks[0])['@graph']
            types = [n['@type'] for n in graph]
            if name == 'index.html':
                self.assertEqual(types, ['WebSite'])
                self.assertEqual(graph[0]['url'], 'https://the-reefer.com/')
                continue
            crumbs = graph[0]
            self.assertEqual(crumbs['@type'], 'BreadcrumbList', name)
            self.assertEqual(crumbs['itemListElement'][-1]['item'], f'https://the-reefer.com/{name}')
        for code, state in perm['jurisdictions'].items():
            name = re.sub(r'[^a-z0-9]+', '-', state.lower()).strip('-') + '.html'
            graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', self.read(name), re.S).group(1))['@graph']
            faq = [n for n in graph if n['@type'] == 'FAQPage']
            asked = {q['name'] for q in faq[0]['mainEntity']} if faq else set()
            # Only questions with a reviewed answer are marked up, each one visible on the page.
            self.assertEqual(asked, {questions[q] for q in answered.get(code, set())}, name)

    def test_sitemap_dates_are_the_pages_own_checked_dates(self):
        import re
        from datetime import date
        sitemap = self.read('sitemap.xml')
        entries = re.findall(r'<url><loc>https://the-reefer\.com/([^<]*)</loc>(?:<lastmod>([^<]+)</lastmod>)?</url>', sitemap)
        self.assertEqual(len(entries), sitemap.count('<url>'))
        dated = 0
        for path, lastmod in entries:
            page = self.out / (path + 'index.html' if path.endswith('/') or not path else path)
            self.assertEqual(lastmod or None, build_pages_site.page_lastmod(page.read_text(encoding='utf-8')), path)
            if lastmod:
                dated += 1
                self.assertLessEqual(date.fromisoformat(lastmod), date.today(), path)
        for name in self.result['national']:
            if re.fullmatch(r'law-.*|[a-z-]+\.html', name) and re.search(r'checked (?:January|February|March|April|May|June|July|August|September|October|November|December) \d', self.read(name)):
                self.assertIn(f'/{name}</loc><lastmod>', sitemap, f'{name} shows a checked date, so the sitemap gives one')
        self.assertGreater(dated, 250)

    def test_lastmod_ignores_scripts_and_future_dates(self):
        from datetime import date
        text = ('<p>Checked October 3, 2026 [1]</p><p class="muted">retrieved November 20, 2026</p>'
                '<script>var x="checked December 1, 2026"</script><p>updated January 9, 2027</p><p>Event on December 2, 2026</p>')
        self.assertEqual(build_pages_site.page_lastmod(text, today=date(2026, 11, 27)), '2026-11-20')
        self.assertIsNone(build_pages_site.page_lastmod('<p>No dates here.</p>', today=date(2026, 11, 27)))

    def test_high_ground_summit_is_on_the_home_page_only(self):
        from datetime import date
        page = '<html><head></head><body><a class="a11y-skip" href="#x">Skip to main content</a><main>x</main></body></html>'
        self.assertEqual(build_pages_site.add_summit(page, today=date(2026, 12, 1)), page)
        home_in = page.replace('<main>x</main>', '<section class="hero">h</section><main>x</main>')
        on = build_pages_site.add_summit(home_in, home=True, today=date(2026, 12, 1))
        self.assertLess(on.index('class="hero"'), on.index('summit-card'))
        self.assertIn('href="https://ohioweed.org/summit.html"', on)
        self.assertEqual(build_pages_site.add_summit(on, home=True, today=date(2026, 12, 1)), on)
        self.assertEqual(build_pages_site.add_summit(home_in, home=True, today=date(2027, 1, 18)), home_in)
        for name in ('budtender-guide.html', 'pennsylvania-directory.html', 'ohio.html'):
            self.assertNotIn('data-summit', self.read(name), name)
        if date.today() < build_pages_site.SUMMIT_ENDS:
            home = self.read('index.html')
            self.assertLess(home.index('class="hero"'), home.index('summit-card'))
            self.assertIn('alt="High Ground: Ohio Cannabis Summit poster, A Cannabis Community Event.', home)

    def test_committed_files_are_untouched(self):
        self.assertIn('noindex', (ROOT / 'national/index.html').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
