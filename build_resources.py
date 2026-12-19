"""Build source-reviewed consumer routes without changing the organization dataset."""
import html
from pathlib import Path
from directory_brand import brand_page, made_for_you
from directory_data import load_resource_routes
from site_visuals import icon, section_heading, with_css
ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'resources.html'
REVIEWED = '2026-10-09'
DCC = 'https://com.ohio.gov/divisions-and-programs/cannabis-control'
RESOURCES = load_resource_routes()
# One icon per route (owner direction, November 24, 2026: visuals and symbols to make long pages scannable).
# A route without one still builds, with no icon.
ROUTE_ICONS = {'business': 'briefcase', 'advocacy': 'megaphone', 'dispensaries': 'store', 'seeds': 'sprout', 'records': 'order',
               'medical': 'medcard', 'rules': 'scale', 'community': 'people'}


def heading(key, title):
    """A section heading, with its route's icon in front when it has one. Titles are already HTML-safe text."""
    return section_heading(2, title, ROUTE_ICONS[key]) if key in ROUTE_ICONS else f'<h2>{title}</h2>'

# "More help made for you" (owner direction, November 28, 2026: guides link to each other by how visitors identify).
# Each line names how a visitor may describe themselves and the free guide made for them.
OHIO_VETERAN_GROW = 'https://ohioweed.org/veteran-grow.html'
# December 5, 2026: cannabis workers and VA home loans, a guide on the-reefer.com (national/cannabis-home-loans.html).
REEFER_HOME_LOANS = 'https://the-reefer.com/cannabis-home-loans.html'


def made_for_you_section():
    items = []
    for key, who, name, url, what in made_for_you(leave_out=(), ohio=True):
        extra = (f' Ohio veterans who grow: <a href="{OHIO_VETERAN_GROW}">classes and connections for veteran growers on OhioWeed</a>.'
                 f' Work in Ohio cannabis and want a VA home loan: <a href="{REEFER_HOME_LOANS}">why lenders say no, what to do now and the bill that would change it</a>.'
                 if key == 'vets' else '')
        items.append(f'<li><strong>{html.escape(who)}:</strong> <a href="{html.escape(url, quote=True)}">{html.escape(name, quote=False)}</a>. '
                     f'{html.escape(what, quote=False)}{extra}</li>')
    return ('<section id="made-for-you">' + section_heading(2, 'More help made for you', 'people')
            + '<p>Free guides from the same team, each made for the people it names.</p>'
            + '<ul class="made-for-you">' + ''.join(items) + '</ul><p><a href="#start">Back to choices</a></p></section>')


def main():
 sections = ['<section id="advocacy">' + heading('advocacy', 'Have a say in Ohio cannabis policy') + '<p>Find your lawmakers, see who controls laws and rules, and build a personal letter about consumption lounges and SB 56 restrictions.</p><p><a href="advocacy.html">Open the advocacy guide and letter builder</a></p></section>']
 for key,title,items in RESOURCES:
  cards = ''.join(f'<article><h3><a href="{html.escape(url,quote=True)}">{html.escape(name)}</a></h3><p>{html.escape(desc)}</p><p class="review">Source reviewed {REVIEWED} · <a href="{html.escape(url,quote=True)}">Open source / take next step</a></p></article>' for name,url,desc in items)
  if key == 'records':
   cards = '<p><strong><a href="expungement.html">Start the Ohio expungement &amp; record-sealing guide →</a></strong></p><p>Choose a route, check waiting periods and fees, gather documents, and prepare for the court process. Reviewed October 18, 2026.</p>' + cards
  sections.append(f'<section id="{key}">{heading(key, title)}{cards}<p><a href="#start">Back to choices</a></p></section>')
 sections.append(made_for_you_section())
 nav = ''.join(f'<a class="choice vic" href="#{key}">{icon(ROUTE_ICONS[key]) if key in ROUTE_ICONS else ""}{html.escape(title)}</a>' for key,title,_ in RESOURCES)
 nav += f'<a class="choice vic" href="#made-for-you">{icon("people")}More help made for you</a>'
 page = '''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ohio Cannabis Consumer Resources | Veteran Home Guardians</title><meta name="description" content="Source-reviewed Ohio cannabis routes for dispensaries, seeds, record clearing, medical patients, rules and community."><style>
 :root{--ink-soft:#555;--field-deep:#9d0927}*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#faf9f6;color:#25282b;font:16px/1.6 system-ui,sans-serif}.wrap{max-width:960px;margin:auto;padding:28px 20px}a{color:var(--field-deep);overflow-wrap:anywhere}a:focus-visible{outline:3px solid #9d0927;outline-offset:4px}h1{font-size:clamp(1.8rem,5vw,2.5rem);line-height:1.2}h2{line-height:1.3}h3{font-size:1.05rem;margin:0}p{max-width:78ch}.choices{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:12px}.choice{padding:16px;border:1px solid #ccc;background:white;font-weight:650;text-decoration:none}.choice:hover{border-color:#9d0927}section{scroll-margin-top:20px;margin-top:42px;border-top:3px solid #ba0c2f;padding-top:12px}article{padding:18px 0;border-bottom:1px solid #ddd}article p{margin:8px 0}.review,footer{font-size:.83rem;color:#555}footer{margin-top:35px;border-top:1px solid #ccc;padding-top:20px}.made-for-you{padding-left:1.2em}.made-for-you li{margin:.6em 0;max-width:78ch}__VHG_CSS__ @media print{.choices{display:none}section,article{break-inside:avoid}body{background:white}}@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
 </style></head><body><main class="wrap" id="start">__VHG_BRAND__<p><a href="index.html">← Full organization directory</a></p><h1>What do you need?</h1><p>__LANDING_INTRO__</p><nav class="choices" aria-label="Choose a resource">__NAV__</nav><p class="review">Reviewed October 9, 2026. These are referral routes, not a complete local provider list. Seed catalogs are not endorsements or guarantees of lawful delivery. Confirm current eligibility, availability and requirements with the provider.</p><section id="business">__BUSINESS_HEADING__<p><a href="directory.html">Search businesses and capabilities</a> · <a href="assessment.html">Check business readiness</a> · <a href="compliance.html">Compliance policies and a free policy builder</a></p></section>__SECTIONS__<footer><p>A Veteran Home Guardians resource, maintained by Travis Vought. Add a missing resource or report a correction: <a href="__UPDATE_URL__">send us a note</a>.</p><p>Consumer routes are listed separately from the directory’s organization counts. Legal summaries point to the source and do not determine your individual eligibility.</p><p><a href="index.html">Organization directory</a> · <a href="relationships.html">Business relationships</a></p></footer></main></body></html>'''
 page = page.replace('__NAV__',nav).replace('__SECTIONS__',''.join(sections)).replace('__BUSINESS_HEADING__', heading('business', 'Find a business service'))
 OUT.write_text(brand_page(with_css(page), OUT.name),encoding='utf-8')
 print(f'Built {OUT.name}: {len(RESOURCES)} consumer routes')
if __name__ == '__main__': main()
