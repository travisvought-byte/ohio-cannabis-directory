"""The same state on the family's other free guides (owner direction, November 28 and December 10, 2026:
guides link to each other wherever relevant and route visitors by how they identify).

Every state page on every guide ends with one "More for <State> from our other free guides" list, in the same
order and the same words, built by state_links() below. The same file is copied into each guide's repository
(abuseofoffice, mobility, ocr, ohio-cannabis-directory, ohiomom, vhg-veteran-resident-guide), so change it in all of
them together. Every address was checked to exist in its guide's repository on December 10, 2026 (all 50 states and
D.C.); Nina's Map and Earth Rules state pages were checked by Afromaps' import (data/state-guides.json).

Usage:
    from family_states import state_section
    html = state_section('TX', 'Texas', 'texas', leave_out=('mob',), up='../')
"""
from html import escape as E

# key, guide name, label pattern, who it is for, address pattern. {st} is the lower-case code, {slug} the state slug.
ROWS = [
    ('vets', 'Veteran Resource Guide', '{name}', 'veterans and their families',
     'https://guide.vethomeguard.org/{st}.html'),
    ('mob', 'Mobility Talk', '{name}', 'disability and mobility help',
     'https://mobilitytalk.org/states/{slug}.html'),
    ('ymt', 'Yoga Mom Talk', '{name}', 'moms, parents and families',
     'https://www.yogamomtalk.com/states/{st}.html'),
    ('nina', "Nina's Map", '{name}', 'Native and Indigenous people',
     'https://ninas-map.com/states/{slug}.html'),
    ('afro', 'Afromaps', '{name}', 'Black communities: organizing, land, funding and help',
     'https://afromaps.org/states/{slug}.html'),
    ('latino', 'Yoga Mom Talk', 'Latino groups in {name}', 'Latino and Hispanic families',
     'https://www.yogamomtalk.com/latino/{st}.html'),
    ('aapi', 'Yoga Mom Talk', 'Asian American and Pacific Islander groups in {name}', 'AAPI families',
     'https://www.yogamomtalk.com/aapi/{st}.html'),
    ('aoo', 'Abuse of Office', 'family court in {name}', 'custody, child support and divorce, step by step',
     'https://abuseofoffice.org/family-court-guide/{slug}.html'),
    ('reefer', 'The Reefer', '{name}', 'cannabis laws and help',
     'https://the-reefer.com/{slug}.html'),
    ('bingo', 'Find Bingo', '{name}', 'bingo games and senior centers near you',
     'https://www.findbingo.org/{slug}/'),
    ('earth', 'Earth Rules', 'support groups in {name}', 'AA, NA, Al-Anon, NAMI, grief groups and more',
     'https://earthrules.org/help-groups/{slug}.html'),
]
# Ohio's pages on two guides live at other addresses.
OHIO = {
    'vets': 'https://guide.vethomeguard.org/?state=OH',
    'afro': 'https://afromaps.org/ohio.html',
    'bingo': 'https://www.findbingo.org/ohio/',
}
# Yoga Mom Talk's Latino and AAPI sections belong to Yoga Mom Talk, so leaving out 'ymt' leaves them out too.
SAME_SITE = {'latino': 'ymt', 'aapi': 'ymt'}


def state_links(code, name, slug, leave_out=()):
    """[(key, guide, label, who, url)] for one state, leaving out this site's own rows."""
    code, st = code.upper(), code.lower()
    out = []
    for key, guide, label, who, url in ROWS:
        if key in leave_out or SAME_SITE.get(key) in leave_out:
            continue
        url = OHIO.get(key) if code == 'OH' and key in OHIO else url.format(st=st, slug=slug)
        out.append((key, guide, label.format(name=name), who, url))
    return out


def state_section(code, name, slug, leave_out=(), cls='family-states', heading='h2', icon=''):
    """The finished list as HTML: a labelled <section> with a heading and one link per guide.
    `cls` lets each site use its own panel class; `icon` is optional decorative markup (aria-hidden) for the heading."""
    hid = 'family-states-h'
    items = ''.join(
        f'<li><a href="{E(url)}">{E(guide)}: {E(label)}</a> ({E(who)})</li>'
        for _key, guide, label, who, url in state_links(code, name, slug, leave_out))
    return (f'<!--family-states--><section class="{E(cls)}" aria-labelledby="{hid}">'
            f'<{heading} id="{hid}">{icon}More for {E(name)} from our other free guides</{heading}>'
            f'<ul>{items}</ul></section><!--/family-states-->')


if __name__ == '__main__':
    print(state_section('TX', 'Texas', 'texas', leave_out=('mob',)))
