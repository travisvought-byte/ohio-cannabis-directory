"""Puffin, The Reefer's mascot, drawn as plain SVG.

Owner's request, December 5, 2026: a puffin mascot whose catchphrase is "The proof is in the puffin." He smokes weed
and tells people what weed is good, because the best way to find the best weed is to smell it or smoke it. He is the
ship's cargo tester: he stands lookout on the bow of the home page ship (build_national.ship_art) and gives his nose
test on Cannabis 101 (build_world.learn_page). Owner picked both spots on December 5, 2026.

Run it to rewrite the stand-alone files in assets/the-reefer/ (puffin-*.svg) for posts and other pages:
    python3 puffin.py
"""
import sys, pathlib

INK, INK2 = '#1c2127', '#323a43'
FACE, SHADE, BELLY = '#f4f2ea', '#d6dad5', '#faf8f1'
SLATE, YEL, ORG, ORGDK = '#56687a', '#f2c14e', '#e8562a', '#a93a15'
FOOT, FOOTDK = '#f0892b', '#c4661a'
BAND, BANDDK, BANDDOT = '#2f7d4f', '#1d4a37', '#8fd1a3'
PAPER, CRUTCH, EMBER, SMOKE = '#f6f2e4', '#d8b98a', '#ff7a1a', '#cfd8db'
LID = '#b9c1c7'


def body(wing='rest'):
    s = []
    # feet: a webbed paddle each, pointing the way he faces
    for dx in (0, 26):
        s.append(f'<path d="M{80+dx} 248 L{92+dx} 248 L{114+dx} 263 Q{98+dx} 268 {78+dx} 266 Z" fill="{FOOT}" stroke="{FOOTDK}" stroke-width="1.5" stroke-linejoin="round"/>'
                 f'<path d="M{86+dx} 252 L{88+dx} 265 M{92+dx} 252 L{100+dx} 265" stroke="{FOOTDK}" stroke-width="1.2" fill="none"/>')
    s.append(f'<path d="M102 112 C54 112 40 168 44 204 C48 238 74 252 106 252 C138 252 160 236 162 200 C165 164 150 112 102 112 Z" fill="{INK}"/>')
    s.append(f'<path d="M122 130 C150 140 160 180 156 208 C152 236 134 248 112 248 C96 248 90 230 95 204 C100 172 102 142 122 130 Z" fill="{BELLY}"/>')
    if wing == 'rest':
        s.append(f'<path d="M72 138 C52 158 50 208 70 238 C80 222 88 192 86 162 C85 148 80 138 72 138 Z" fill="{INK2}"/>'
                 f'<path d="M72 150 C64 170 64 200 70 222" stroke="{INK}" stroke-width="1.5" fill="none"/>')
    return ''.join(s)


def head(eyes='stoned', bandana=True):
    s = [f'<circle cx="112" cy="82" r="44" fill="{INK}"/>',
         f'<ellipse cx="125" cy="86" rx="30" ry="33" fill="{FACE}"/>',
         f'<path d="M98 104 C108 118 132 122 150 112 C140 120 112 124 98 104 Z" fill="{SHADE}"/>',
         # the grey line that runs back from a puffin's eye
         f'<path d="M128 79 C120 82 112 84 104 82" stroke="{LID}" stroke-width="2" fill="none" stroke-linecap="round"/>']
    ex, ey = 134, 76
    s.append(f'<path d="M{ex-3.5} {ey-12} L{ex+3.5} {ey-12} L{ex} {ey-20} Z" fill="{SLATE}"/>')
    if eyes in ('stoned', 'wink-stoned'):
        s.append(f'<circle cx="{ex}" cy="{ey}" r="9.5" fill="{ORG}"/><circle cx="{ex}" cy="{ey}" r="6.6" fill="{INK}"/>'
                 f'<circle cx="{ex+2.2}" cy="{ey+2.4}" r="1.9" fill="#fff"/>'
                 f'<path d="M{ex-9.6} {ey+1.5} A9.6 9.6 0 0 1 {ex+9.6} {ey+1.5} Z" fill="{LID}"/>'
                 f'<path d="M{ex-10} {ey+1.8} Q{ex} {ey+3} {ex+10} {ey+1.8}" stroke="{INK}" stroke-width="2.2" fill="none" stroke-linecap="round"/>')
    elif eyes == 'closed':
        s.append(f'<circle cx="{ex}" cy="{ey}" r="9.5" fill="{ORG}"/><circle cx="{ex}" cy="{ey}" r="7" fill="{LID}"/>'
                 f'<path d="M{ex-7.5} {ey-1} Q{ex} {ey+7} {ex+7.5} {ey-1}" stroke="{INK}" stroke-width="2" fill="none" stroke-linecap="round"/>')
    elif eyes == 'wink':
        s.append(f'<circle cx="{ex}" cy="{ey}" r="9.5" fill="{ORG}"/><circle cx="{ex}" cy="{ey}" r="7" fill="{LID}"/>'
                 f'<path d="M{ex-7.5} {ey+2} Q{ex} {ey-6} {ex+7.5} {ey+2}" stroke="{INK}" stroke-width="2" fill="none" stroke-linecap="round"/>')
    if bandana:
        s.append(f'<path d="M68 82 C64 44 104 28 140 38 C152 42 158 50 158 58 C132 48 98 54 76 86 Z" fill="{BAND}"/>'
                 f'<path d="M76 86 C98 54 132 48 158 58" stroke="{BANDDK}" stroke-width="2.5" fill="none"/>'
                 f'<g fill="{BANDDOT}"><circle cx="96" cy="46" r="2.4"/><circle cx="118" cy="40" r="2.4"/><circle cx="140" cy="45" r="2.2"/><circle cx="84" cy="62" r="2.2"/><circle cx="106" cy="56" r="2.2"/><circle cx="128" cy="50" r="2"/></g>'
                 f'<path d="M72 74 L44 62 L52 78 Z" fill="{BAND}"/><path d="M72 80 L48 94 L60 98 Z" fill="{BANDDK}"/>'
                 f'<circle cx="72" cy="77" r="6" fill="{BANDDK}"/>')
    return ''.join(s)


def beak():
    s = [f'<path d="M146 56 C164 56 188 72 196 90 C188 97 168 106 146 110 Z" fill="{ORG}"/>',
         f'<path d="M146 56 C150 56 153 57 155 58 L155 108 C152 109 149 110 146 110 Z" fill="{SLATE}"/>',
         f'<path d="M155 59 L155 107" stroke="{YEL}" stroke-width="3" stroke-linecap="round"/>',
         f'<path d="M174 66 C179 76 179 92 175 101 M184 75 C187 82 187 91 184 96" stroke="{ORGDK}" stroke-width="1.6" fill="none" stroke-linecap="round"/>',
         f'<path d="M152 91 Q172 97 195 90" stroke="{ORGDK}" stroke-width="1.8" fill="none" stroke-linecap="round"/>',
         f'<circle cx="151" cy="91" r="3.2" fill="{YEL}"/>']
    return ''.join(s)


def joint(x=186, y=95, smoke=True, ring=False):
    tx, ty = x + 32, y + 9
    s = [f'<path d="M{x} {y} L{tx} {ty}" stroke="{PAPER}" stroke-width="6" stroke-linecap="round"/>',
         f'<path d="M{x} {y} L{x+7} {y+2}" stroke="{CRUTCH}" stroke-width="6" stroke-linecap="round"/>',
         f'<circle cx="{tx+1}" cy="{ty+.4}" r="3.6" fill="{EMBER}"/>']
    if smoke:
        s.append(f'<path d="M{tx+2} {ty-4} C{tx-6} {ty-16} {tx+10} {ty-24} {tx+2} {ty-36} C{tx-6} {ty-46} {tx+8} {ty-54} {tx+2} {ty-64}" '
                 f'stroke="{SMOKE}" stroke-width="6" fill="none" stroke-linecap="round" opacity=".75"/>'
                 f'<circle cx="{tx+4}" cy="{ty-70}" r="5" fill="{SMOKE}" opacity=".6"/><circle cx="{tx-3}" cy="{ty-80}" r="3.5" fill="{SMOKE}" opacity=".45"/>')
    if ring:
        s.append(f'<ellipse cx="{tx-6}" cy="{ty-58}" rx="12" ry="8" stroke="{SMOKE}" stroke-width="4" fill="none"/>')
    return ''.join(s)


def bud(cx, cy):
    s = [f'<g>'
         f'<circle cx="{cx-8}" cy="{cy+2}" r="9" fill="#4f8a3a"/><circle cx="{cx+7}" cy="{cy+3}" r="9" fill="#5e9a44"/>'
         f'<circle cx="{cx}" cy="{cy-7}" r="10" fill="#6fae4d"/><circle cx="{cx-1}" cy="{cy+9}" r="8" fill="#4a8236"/>'
         f'<path d="M{cx-6} {cy-6} l-4 -6 M{cx+5} {cy-2} l6 -5 M{cx-2} {cy+6} l-5 4 M{cx+8} {cy+8} l5 3 M{cx+1} {cy-13} l1 -6" stroke="#e07b2a" stroke-width="1.8" stroke-linecap="round"/>'
         f'<g fill="#f3f7ee"><circle cx="{cx-10}" cy="{cy}" r="1.2"/><circle cx="{cx+4}" cy="{cy-9}" r="1.2"/><circle cx="{cx+9}" cy="{cy+2}" r="1.2"/><circle cx="{cx-3}" cy="{cy+10}" r="1.2"/><circle cx="{cx+1}" cy="{cy-2}" r="1.1"/></g>'
         f'</g>']
    return ''.join(s)


def pose(kind):
    if kind == 'chill':
        return body() + head('stoned') + beak() + joint()
    if kind == 'sniff':
        wing = (f'<path d="M72 140 C96 122 140 118 170 126 C178 130 177 139 168 142 C138 144 106 156 84 182 C74 168 70 152 72 140 Z" fill="{INK2}"/>'
                f'<path d="M92 150 C112 138 140 134 162 136" stroke="{INK}" stroke-width="1.5" fill="none"/>')
        smell = ''.join(f'<path d="M{172+i*9} {118-i*2} q-5 -6 0 -11 q5 -5 0 -11" stroke="#7fb36a" stroke-width="2.4" fill="none" stroke-linecap="round"/>' for i in range(3))
        return body(wing=None) + head('closed') + beak() + wing + bud(180, 132) + smell
    if kind == 'approve':
        wing = (f'<path d="M72 140 C96 150 136 158 160 154 C166 152 166 146 164 136 C162 126 172 124 175 134 C180 150 180 164 168 172 C136 180 100 182 80 186 C70 172 68 154 72 140 Z" fill="{INK2}"/>'
                f'<path d="M90 160 C116 166 140 168 160 166" stroke="{INK}" stroke-width="1.5" fill="none"/>')
        return body(wing=None) + head('wink') + beak() + joint(smoke=False, ring=True) + wing
    raise SystemExit('unknown pose ' + kind)


TITLES = {
    'chill': ('Puffin, at ease', 'A cartoon puffin in a green bandana with a relaxed, half-lidded look and a lit joint in his big orange beak, smoke curling up.'),
    'sniff': ('Puffin doing the nose test', 'A cartoon puffin with his eyes shut in bliss, holding a green bud up to his beak and smelling it.'),
    'approve': ('Puffin gives it his stamp', 'A cartoon puffin winking, one wing raised like a thumbs-up, blowing a smoke ring from the joint in his beak.'),
}


def svg(kind, size=None):
    title, desc = TITLES[kind]
    wh = f' width="{size}" height="{int(size*280/240)}"' if size else ''
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 280"{wh} role="img" aria-labelledby="t d">'
            f'<title id="t">{title}</title><desc id="d">{desc}</desc>{pose(kind)}</svg>\n')


def badge_group(clip='puffin-clip'):
    """The round icon's drawing (128 x 128 units): his head in a green circle with a gold ring. It reads at 32 px."""
    inner = head('stoned') + beak() + joint(smoke=True)
    return (f'<defs><clipPath id="{clip}"><circle cx="64" cy="64" r="58"/></clipPath></defs>'
            f'<circle cx="64" cy="64" r="62" fill="#e9b949"/><circle cx="64" cy="64" r="58" fill="#1d4a37"/>'
            f'<g clip-path="url(#{clip})"><g transform="translate(-11 18) scale(0.56)">'
            f'<path d="M62 110 C40 140 40 200 60 230 L170 230 C176 190 168 140 150 112 Z" fill="{INK}"/>'
            f'<path d="M124 124 C150 134 158 170 156 230 L112 230 C104 190 106 150 124 124 Z" fill="{BELLY}"/>{inner}</g></g>')


def badge(size=None, decorative=False, clip='puffin-clip', cls=''):
    """The icon as a whole <svg>. Decorative copies (next to his name) are hidden from screen readers."""
    wh = f' width="{size}" height="{size}"' if size else ''
    c = f' class="{cls}"' if cls else ''
    label = ' aria-hidden="true" focusable="false"' if decorative else ' role="img" aria-labelledby="puffin-badge-t"'
    title = '' if decorative else '<title id="puffin-badge-t">Puffin, The Reefer mascot</title>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128"{wh}{c}{label}>{title}{badge_group(clip)}</svg>'


def rim(color='#9fb6c0'):
    """A thin moonlit edge around his dark back, for the night scene, so he doesn't vanish into the dark hull and sails."""
    return (f'<g fill="none" stroke="{color}" stroke-width="5" stroke-linejoin="round">'
            f'<path d="M102 112 C54 112 40 168 44 204 C48 238 74 252 106 252 C138 252 160 236 162 200 C165 164 150 112 102 112 Z"/>'
            f'<circle cx="112" cy="82" r="44"/></g>')


def on_ship(x=538, y=461, scale=0.3):
    """Puffin standing lookout on the bow rail of the home page ship (feet at x, y in the ship picture's units).
    Decorative here: the picture's own label names him."""
    return (f'<g class="puffin" aria-hidden="true" transform="translate({x - 110*scale:.1f} {y - 264*scale:.1f}) scale({scale})">'
            + rim() + pose('chill') + '</g>')


LINES = [
    'Crack the jar and take a whiff. Your nose knows before the label does.',
    'If it smells like hay, it\'s a nay. If it smells like gas, it\'ll pass.',
    'Tight, sticky and stinky. That\'s the holy trinity.',
    'THC percent is a number. Flavor is a feeling. I trust feelings.',
]
CATCHPHRASE = 'The proof is in the puffin.'


def nose_test_box():
    """Puffin's box on Cannabis 101: his icon, who he is and his tips. His opinions, kept apart from the sourced cards."""
    tips = ''.join(f'<li>“{t}”</li>' for t in LINES)
    return ('<aside class="puffin-box" aria-labelledby="puffin-h">' + badge(72, decorative=True, cls='pb-icon')
            + '<div><h2 id="puffin-h">Puffin’s nose test</h2>'
            '<p>Puffin is The Reefer’s cargo tester. Nothing comes aboard until it passes his nose test and his smoke test. '
            'Best way to find the best weed? Smell it, then smoke it.</p>'
            f'<ul>{tips}</ul><p class="pb-tag">{CATCHPHRASE}</p></div></aside>')


NOSE_TEST_CSS = ('.puffin-box{display:flex;gap:16px;align-items:flex-start;margin:28px 0;padding:16px 18px;background:var(--note);'
                 'border:2px solid var(--gold);border-radius:16px}.puffin-box .pb-icon{flex:none;width:72px;height:72px}'
                 '.puffin-box h2{margin:0 0 .3em;font-size:1.2rem}.puffin-box p{margin:.3em 0}.puffin-box ul{margin:.4em 0;padding-left:1.1em}'
                 '.puffin-box li{margin:.25em 0}.puffin-box .pb-tag{font-weight:800;color:var(--ink)}'
                 '@media(max-width:480px){.puffin-box{flex-direction:column;gap:8px}.puffin-box .pb-icon{width:56px;height:56px}}')


if __name__ == '__main__':
    out = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent / 'assets/the-reefer'
    out.mkdir(parents=True, exist_ok=True)
    for k in TITLES:
        (out / f'puffin-{k}.svg').write_text(svg(k), encoding='utf-8')
    (out / 'puffin-badge.svg').write_text(badge() + '\n', encoding='utf-8')
