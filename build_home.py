"""Publish a directory-first entry point; preserve existing search and record URLs."""
from pathlib import Path
from directory_data import RELEASE, load_records
from directory_brand import canonical_url, more_guides, site_origin

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'index.html'

TEMPLATE = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ohio Cannabis Industry Directory | Ohio Cannabis Directory</title>
<meta name="description" content="Find Ohio cannabis businesses, industry contacts, suppliers and service providers in a free source-linked directory.">
<link rel="canonical" href="__CANONICAL__">
<meta property="og:type" content="website">
<meta property="og:title" content="Ohio Cannabis Industry Directory">
<meta property="og:description" content="Browse Ohio cannabis businesses, industry contacts, suppliers and service providers in a free source-linked directory.">
<meta property="og:image" content="https://weed.vethomeguard.org/assets/vhg-logo.png">
<script>location.replace('directory.html'+location.search+location.hash);</script>
<meta http-equiv="refresh" content="0;url=directory.html">
<style>
body{margin:0;background:#f6f7f8;color:#212325;font:16px/1.6 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:760px;margin:8vh auto;padding:24px}
h1{font-size:clamp(28px,4vw,40px);line-height:1.15}
a{color:#70071c;text-underline-offset:3px}
nav{display:flex;flex-wrap:wrap;gap:12px 22px;margin-top:24px}
nav a{min-height:44px;display:inline-flex;align-items:center}
.site-footer{max-width:760px;margin:0 auto;padding:18px 24px;border-top:1px solid #bfc6cb;font-size:14px}
</style>
</head>
<body>
<main>
<h1>Ohio Cannabis Industry Directory</h1>
<p>Find Ohio cannabis businesses, people, suppliers and service providers. Search 516 publishable organizations, with contact details and source evidence.</p>
<p><strong><a href="directory.html">Open the searchable industry directory →</a></strong></p>
<nav aria-label="Primary">
<a href="directory.html">Business directory</a>
<a href="pennsylvania-directory.html">Pennsylvania directory</a>
<a href="state.html?state=PA">Pennsylvania portal</a>
<a href="relationships.html">Business connections</a>
<a href="locations.html">Find a dispensary</a>
<a href="buyer-guide.html">Shop smart</a>
<a href="ancestry.html">Strains</a>
<a href="seeds.html">Seeds &amp; growing</a>
<a href="knowledge.html">Learn</a>
<a href="resources.html">More resources</a>
<a href="expungement.html">Record clearing</a>
<a href="assessment.html">Business self-check</a>
<a href="compliance.html">Compliance policies</a>
<a href="advocacy.html">Advocacy</a>
<a href="cannabis-prisoners.html">Cannabis prisoners</a>
<a href="compare.html">Compare states</a>
<a href="https://guide.vethomeguard.org/">Veteran Resident Guide</a>
</nav>
<p><strong>Looking for cannabis seeds?</strong> <a href="seeds.html">Browse the seed supplier directory</a>, including Ohio breeders, seed banks, and growing supplies.</p>
<section id="email-signup" class="email-signup" aria-labelledby="email-signup-title" style="max-width:640px;margin:2rem auto;padding:1.25rem 1.25rem 1rem;border:2px solid #2f4f7f;border-radius:12px;background:#f6f8fc;color:#1b2430"><h2 id="email-signup-title" style="margin:0 0 .4rem;font-size:1.35rem">✉️ <span>Get The Reefer's monthly email</span></h2><p style="margin:0 0 .75rem">New dispensaries, deals and Ohio cannabis news, in one short email a month. Adults 21 and over. Free, and you can unsubscribe any time.</p><iframe src="https://www.zeffy.com/en-US/embed/newsletter-form/get-the-reefers-monthly-email" title="Monthly email sign-up form: enter your email address and press Submit" loading="lazy" style="display:block;width:100%;height:300px;border:0;border-radius:8px;background:#fff"></iframe><p style="margin:.6rem 0 0;font-size:.95rem">Form not showing? <a href="https://www.zeffy.com/en-US/embed/newsletter-form/get-the-reefers-monthly-email">Open the sign-up form on its own page</a>.</p></section>
</main>
<footer class="site-footer"><a href="pennsylvania-directory.html">Pennsylvania directory</a> · <a href="state.html?state=PA">Pennsylvania portal</a> · Created and maintained by <a href="work-with-travis.html">Travis Vought</a> · Shared in support of Veteran Home Guardians · <a href="https://www.zeffy.com/en-US/donation-form/giving-tuesday-no-veteran-left-isolated">Give to VHG on Giving Tuesday</a> · release v__VERSION____MORE_GUIDES__</footer>
</body>
</html>
'''

def main():
    count = sum(not row['Category'].startswith('Out of scope') for row in load_records(include_withdrawn=False))
    OUT.write_text(site_origin(TEMPLATE).replace('__CANONICAL__', canonical_url('directory.html')).replace('__VERSION__', RELEASE['version']).replace('__MORE_GUIDES__', more_guides(leave_out=None)).replace('516 publishable organizations', f'{count} publishable organizations'), encoding='utf-8')

if __name__ == '__main__':
    main()
