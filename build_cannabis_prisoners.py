"""Build cannabis-prisoners.html: how to help people still in prison for cannabis.

Owner direction, December 16, 2026: more visibility for people locked up for cannabis, support for their legal
teams, letters to the officials who can release them, and letter circles anyone can host. Every outside link on
the page comes from data/cannabis-prisoners.json, with the date its source was read; the build stops if the page
links a source the file does not list, or the file lists one the page never uses.
"""
import html
import json
from datetime import date
from pathlib import Path

from directory_brand import brand_page
from site_visuals import stat_tiles, step_flow, with_css

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'cannabis-prisoners.html'
DATA = ROOT / 'data/cannabis-prisoners.json'

CSS = """*{box-sizing:border-box}body{margin:0;background:#faf9f6;color:#25282b;font:17px/1.65 system-ui,sans-serif}
main{max-width:1000px;margin:auto;padding:24px 20px}h1{font-size:clamp(30px,5vw,46px);line-height:1.12;max-width:22ch}
h2,h3{line-height:1.3}a{color:#8c0924;text-underline-offset:3px;overflow-wrap:anywhere}
a:focus-visible,summary:focus-visible{outline:3px solid #2463a0;outline-offset:3px}section{margin-top:40px;scroll-margin-top:20px}
.intro{padding:20px;background:white;border:1px solid #ccc;border-top:4px solid #ba0c2f}.lead{font-size:1.15rem}
.eyebrow,.source,.muted{font-size:.87rem;color:#555}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}
.cards article{padding:18px;background:white;border:1px solid #ccc;border-radius:8px;min-width:0}.cards h3{margin-top:0}
.go{font-weight:650}ol.plain li,ul.plain li{margin:8px 0}summary{font-weight:650;cursor:pointer;padding:12px 0}
.sources li{margin:6px 0;font-size:.92rem}"""


def load():
    data = json.loads(DATA.read_text(encoding='utf-8'))
    return data, {s['id']: s for s in data['sources']}


def long_date(iso):
    d = date.fromisoformat(iso)
    return f'{d:%B} {d.day}, {d.year}'


def body(src):
    """The page text. src(id, words) links a source from the data file."""
    e = html.escape
    stats = stat_tiles([
        ('lock', 'About 3,000', 'people in federal prison for marijuana trafficking, a U.S. Sentencing Commission count cited by members of Congress in May 2026'),
        ('gavel', '1.9%', 'of federal drug sentences in fiscal year 2026 were for marijuana, about 278 people'),
        ('scale', 'No count', 'Ohio publishes no figure for people in state prison for cannabis alone'),
    ], 'The numbers at a glance')
    steps = step_flow([
        ('If someone you love is locked up', 'briefcase', '#legal'),
        ('Write to people inside', 'send', '#letters'),
        ('Write to the officials who can release them', 'megaphone', '#officials'),
        ('Host a letter circle', 'people', '#circle'),
    ], 'Four ways to help')
    return f"""
<p class="eyebrow">NATIONAL AND OHIO • Checked __CHECKED__</p>
<h1>People still in prison for cannabis</h1>
<div class="intro"><p class="lead">Adults can buy cannabis legally in Ohio and many other states, yet people are still
serving prison time for it. This page shows four ways to help: back a person's legal case, write to people inside,
write to the officials who can release them, and bring others along.</p>{steps}</div>

<section id="numbers"><h2>How many people are still locked up</h2>{stats}
<p>The federal figure comes from the U.S. Sentencing Commission, as cited in a May 28, 2026 letter from members of
Congress asking for commutations ({src('norml-congress-letter', 'NORML report on the letter')}). The fiscal 2026
share comes from the Commission's own {src('ussc-fy2026', 'preliminary year-end data')}: marijuana was 1.9% of
14,631 federal drug cases; the count of about 278 is that share worked out, not a number the report prints.</p>
<p>Most cannabis convictions happen in state courts, and no national count of state prisoners held for cannabis
alone is published. Ohio's prison system reported 3,717 drug commitments in fiscal 2023, 2,334 for possession and
1,289 for trafficking, without saying which drug ({src('lsc-ohio-facts', 'Ohio Legislative Service Commission, from ODRC data')}).</p></section>

<section id="legal"><h2>If someone you love is locked up</h2><div class="cards">
<article><h3>Ask for free legal help</h3><p>The Last Prisoner Project looks for pro bono lawyers to seek clemency or
compassionate release. It takes federal cases and cases in certain states, where the conviction was mainly for
cannabis or psilocybin, with no violent or sexual convictions. A family member can fill out the form.</p>
<p class="go">{src('lpp-legal-help', 'Fill out the loved one questionnaire →')}</p>
<p class="source">Sending the form does not guarantee a lawyer. The National Association of Criminal Defense
Lawyers moved its own cannabis clemency work into this program ({src('nacdl-cji', 'NACDL')}).</p></article>
<article><h3>Federal sentence: ask for a commutation</h3><p>The person in prison files a petition with the Office of
the Pardon Attorney, usually through the warden. Extra pages and documents can go with it, so letters from family,
employers, pastors and neighbors can be part of the petition.</p>
<p class="go">{src('doj-commutation', 'Petition instructions and forms →')}</p></article>
<article><h3>Ohio sentence: ask for clemency</h3><p>The person, their lawyer or someone holding their power of
attorney sends the Ohio Parole Board's clemency application. The application asks for letters of support, and the
Board does not release them.</p>
<p class="go">{src('ohio-clemency', 'Ohio clemency instructions →')}</p></article>
<article><h3>After release in Ohio</h3><p>The {src('ohio-expedited-pardon', "Governor's Expedited Pardon Project")}
gives free help with a pardon, mostly for people 10 or more years past their sentence. Past convictions for possessing
up to 2.5 ounces of marijuana or 15 grams of hashish can be expunged under {src('orc-2953-321', 'R.C. 2953.321')}, a $50
filing with a hearing 45 to 90 days later.</p>
<p class="go"><a href="expungement.html">Walk through Ohio record clearing →</a></p></article>
</div></section>

<section id="letters"><h2>Write to people inside</h2>
<p>A letter tells someone that people outside know their name and are working for their release. The Last Prisoner
Project keeps a list of people in prison for cannabis and will print and mail your letter for you.</p>
<ol class="plain">
<li><strong>Online:</strong> {src('lpp-letters-online', 'pick a person and write a letter online')}. No stamps
or address needed; you give your name and email so they can tell you when it is mailed.</li>
<li><strong>On paper:</strong> the {src('lpp-letter-program', 'letter writing program')} has a guide that follows the
strictest prison mail rules, so a first letter gets through. After that, your pen pal can tell you their facility's
rules and whether email is allowed.</li>
<li><strong>This season:</strong> the {src('lpp-holiday', 'holiday letter drive')} has starter kits and a form to
host a drive.</li></ol>
<p>Good things to write about: that someone is fighting for them, news from your life and town, sports and music.
Keep it friendly and leave legal details to their lawyers.</p></section>

<section id="officials"><h2>Write to the officials who can release them</h2><div class="cards">
<article><h3>Governors</h3><p>Governors decide clemency for state sentences. {src('pardons-to-progress', 'Pardons to Progress')}
sends a short letter to your governor asking for release of people held for cannabis.</p></article>
<article><h3>Congress</h3><p>Members of Congress can press the President, who decides federal clemency, as some did in
the May 2026 letter. Find your {src('house-lookup', 'U.S. Representative')} and your
{src('senate-contact', 'U.S. Senators')}.</p></article>
<article><h3>Ohio lawmakers</h3><p>Use this site's <a href="advocacy.html">letter tool</a> to write to your Ohio
legislators in your own words, or look them up on the <a href="lawmakers.html">lawmakers page</a>.</p></article>
<article><h3>Named cases</h3><p>The Last Prisoner Project's {src('lpp-take-action', 'take action page')} lists
petitions for specific people and how to call or write the offices that hold their case.</p></article>
</div></section>

<section id="circle"><h2>Host a letter circle</h2>
<p>Letters go further in groups. The Last Prisoner Project suggests drives in waiting rooms, break rooms and small
groups of friends ({src('lpp-holiday', 'drive guide')}). Any group can do it: a church, a dispensary, a veterans
post, a family dinner, a senior center.</p>
<ol class="plain"><li>Pick a date and print the letter guide, or bring a laptop for the online list.</li>
<li>In a care home or senior center, ask the staff first, and let each person choose whether to write and what to say.</li>
<li>Write two letters each: one to a person inside, one to a governor or member of Congress.</li>
<li>Mail them together, or send online letters on the spot.</li></ol></section>

<section id="groups"><h2>Groups doing this work</h2>
<p class="muted">Listed so you can find them. None of these groups has partnered with this site.</p>
<ul class="plain">
<li><strong>Last Prisoner Project:</strong> letters, legal help, governor campaigns and reentry support; the main
national hub for cannabis prisoners ({src('lpp-take-action', 'ways to help')}).</li>
<li><strong>FAMM:</strong> works on prison sentences of all kinds, including compassionate release and mandatory
minimums, with letters to lawmakers by state ({src('famm-action', 'action center')}).</li>
<li><strong>The Weldon Project and Mission [Green]:</strong> raises money from cannabis businesses and buyers for
people serving cannabis sentences ({src('weldon', 'site')}). Its site lists no current case list or letter program.</li>
<li><strong>NORML:</strong> reports on federal and state clemency and reform ({src('norml-congress-letter', 'recent report')}).</li>
</ul></section>
"""


def main():
    data, sources = load()
    used = []

    def src(key, words):
        s = sources[key]
        used.append(key)
        return f'<a href="{html.escape(s["url"], quote=True)}">{html.escape(words, quote=False)}</a>'

    text = body(src)
    unused = sorted(set(sources) - set(used))
    if unused:
        raise SystemExit(f'data/cannabis-prisoners.json lists sources the page never uses: {unused}')
    checked = max(s['checked_on'] for s in data['sources'])
    listing = ''.join(
        f'<li>{src(s["id"], s["name"])} · {"Primary source" if s["kind"] == "primary" else "Secondary source"}'
        f' · read {long_date(s["checked_on"])}</li>' for s in data['sources'])
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>People still in prison for cannabis: how to help</title>
<meta name="description" content="How to help people still in prison for cannabis: free legal help, clemency, letters to people inside, letters to governors and Congress, and hosting a letter circle.">
<style>{CSS}__VHG_CSS__</style></head><body><main>__VHG_BRAND__
{text.replace('__CHECKED__', long_date(checked))}
<section id="sources"><h2>Sources</h2><ul class="sources">{listing}</ul>
<p class="source">See something wrong or out of date? Write to <a href="mailto:__VHG_EMAIL__">__VHG_EMAIL__</a>.</p></section>
</main></body></html>"""
    OUT.write_text(brand_page(with_css(page), OUT.name), encoding='utf-8')
    print('Built cannabis-prisoners.html')


if __name__ == '__main__':
    main()
