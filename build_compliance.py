"""Build compliance.html: the written policies Ohio cannabis licensees must keep, by license type with sources, a free
in-browser policy builder, and Travis Vought's paid tailored-policy option (owner direction, December 17, 2026).

Canonical data: data/compliance-policies.json (policies, rules, sources, prices) and
data/anything-of-value-template.json (the full anything-of-value template Travis wrote December 16, 2026).
The builder runs in the visitor's browser (assets/policy-builder.js); nothing typed is sent or stored."""
import html
import json
import re
from pathlib import Path

from directory_brand import brand_page
from site_visuals import icon, step_flow, with_css

ROOT = Path(__file__).parent
OUT = ROOT / 'compliance.html'
NAME = 'compliance.html'
TITLE = 'Cannabis compliance policies for Ohio businesses'
E = lambda s: html.escape(str(s), quote=True)

STYLE = '''body{font:16px/1.6 system-ui;color:#252525;background:#faf9f6;margin:0}main{max-width:1000px;margin:auto;padding:24px}a{color:#a90000}
h1{line-height:1.15;font-size:clamp(28px,4vw,38px)}section{background:white;border:1px solid #ccc;padding:16px;margin:14px 0}
.muted{color:#555;font-size:.9rem}.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.92rem}
th,td{border:1px solid #bbb;padding:6px 8px;text-align:left;vertical-align:top}thead th{background:#f1eee6}
td.no{color:#555}.pol-name{display:flex;gap:8px;align-items:flex-start}.pol-name svg{flex:none;color:#a90000}
label{display:block;margin:10px 0}input,select,button{font:inherit;padding:8px;max-width:100%;box-sizing:border-box}
input:not([type=checkbox]),select{width:100%}.grid{display:grid;grid-template-columns:1fr 1fr;gap:4px 16px}
fieldset{border:1px solid #ccc;margin:12px 0;padding:8px 12px}fieldset label{display:flex;gap:8px;align-items:flex-start;margin:6px 0}
fieldset label.na{color:#666}fieldset input{margin-top:5px}button{cursor:pointer;background:#a90000;color:white;border:0;border-radius:6px;padding:10px 16px}
button.secondary{background:white;color:#a90000;border:2px solid #a90000}.actions{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
#builder-output{border:2px solid #a90000;padding:16px;background:white}#builder-output:focus{outline:3px solid #3367b1}
.policy-doc{border-top:2px solid #ccc;margin-top:18px;padding-top:6px}.policy-doc:first-of-type{border-top:0}
.doc-meta,.doc-note{color:#444;font-size:.92rem}.offers{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px}
.offer{border:1px solid #ccc;padding:14px;border-radius:8px;background:#fffdf7}.offer .price{font-size:1.5rem;font-weight:700;color:#7a0000;margin:4px 0}
button:focus-visible,a:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:3px solid #3367b1;outline-offset:2px}
@media(max-width:700px){main{padding:16px}.grid,.offers{grid-template-columns:1fr}section{padding:12px}}
@media print{body.printing-policies main>*:not(#builder){display:none!important}body.printing-policies #builder>*:not(#builder-output){display:none!important}
body.printing-policies #builder{border:0;padding:0}body.printing-policies #builder-output{border:0;padding:0}.policy-doc{break-before:page}.policy-doc:first-of-type{break-before:auto}}'''


def date_text(iso):
    y, m, d = iso.split('-')
    months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October',
              'November', 'December']
    return f'{months[int(m) - 1]} {int(d)}, {y}'


def rule_cell(rule):
    if rule.startswith('ORC') or rule.startswith('FIN'):
        return rule.replace('; 1301:', '; OAC 1301:')
    return 'OAC ' + rule


def main():
    pol = json.loads((ROOT / 'data/compliance-policies.json').read_text())
    aov = json.loads((ROOT / 'data/anything-of-value-template.json').read_text())
    types = pol['license_types']
    sources = pol['sources']
    policies = pol['policies']
    tailored = pol['tailored']

    # Policies by license type, each cell the rule that requires it.
    head = '<tr><th scope="col">Written policy</th>' + ''.join(f'<th scope="col">{E(t)}</th>' for t in types.values()) + '</tr>'
    rows = []
    for p in policies:
        cells = []
        for key in types:
            rule = p['rules'].get(key)
            cells.append(f'<td>{E(rule_cell(rule))}</td>' if rule else '<td class="no">Not required</td>')
        note = f'<br><span class="muted">{E(p["note"])}</span>' if p.get('note') else ''
        rows.append(f'<tr><th scope="row"><span class="pol-name">{icon(p["icon"])}<span><strong>{E(p["name"])}</strong><br>'
                    f'<span class="muted">{E(p["covers"])}</span>{note}</span></span></th>' + ''.join(cells) + '</tr>')
    table = ('<div class="table-wrap"><table><caption class="muted">OAC is the Ohio Administrative Code, chapter 1301:18 (adult use and '
             'medical). FIN-2026-G001 is FinCEN&#39;s December 10, 2026 guidance to banks; it applies to anyone banking cannabis money, '
             'including vendors and landlords.</caption><thead>' + head + '</thead><tbody>' + ''.join(rows) + '</tbody></table></div>')
    src_list = '<ul>' + ''.join(
        f'<li><a href="{E(s["url"])}">{E(s["name"])}</a>, text as of {date_text(s["as_of"])}</li>' for s in sources.values()) + '</ul>'

    # The builder form.
    type_opts = ''.join(f'<option value="{E(k)}">{E(v)}</option>' for k, v in types.items())
    type_opts += '<option value="vendor">Vendor, landlord or brand that serves licensees</option>'
    boxes = ''.join(
        f'<label><input type="checkbox" id="b-pol-{E(p["id"])}" name="policies" value="{E(p["id"])}">'
        f'<span>{E(p["name"])}{" (full template)" if p["id"] == "anything-of-value" else ""}</span></label>' for p in policies)

    def field(fid, label, kind='text', extra=''):
        return f'<label for="{fid}">{label}<input id="{fid}" type="{kind}"{extra}></label>'

    form = ('<form id="builder-form" novalidate><div class="grid">'
            + field('b-company', 'Legal business name', extra=' autocomplete="organization"')
            + field('b-trade', 'Trade name (optional)')
            + f'<label for="b-type">License type<select id="b-type">{type_opts}</select></label>'
            + field('b-license', 'License number (optional)')
            + field('b-address', 'Facility address', extra=' autocomplete="street-address"')
            + field('b-officer', 'Compliance officer, name and title')
            + field('b-contact', 'Compliance phone or email')
            + field('b-approver', 'Who approves policies (for example, CEO)')
            + field('b-report', 'Who the compliance officer reports to')
            + field('b-alternate', 'Alternate contact for gift questions')
            + field('b-logdays', 'Days to log a gift or offer', 'number', ' min="1" max="30" value="5" inputmode="numeric"')
            + field('b-traindays', 'Days to train new hires', 'number', ' min="1" max="90" value="30" inputmode="numeric"')
            + field('b-effective', 'Effective date', 'date')
            + '</div><fieldset><legend>Policies to draft (the ones your license type needs are ticked)</legend>' + boxes + '</fieldset>'
            '<div class="actions"><button type="submit" data-track="policy-build">Build my draft policies</button></div>'
            '<p id="builder-status" role="status" class="muted">Everything happens in your browser. Nothing you type is sent or saved.</p></form>'
            '<div id="builder-output" tabindex="-1" hidden aria-label="Your draft policies"></div>'
            '<div id="builder-actions" class="actions" hidden><button type="button" id="b-download" data-track="policy-download">Download as a Word document</button>'
            '<button type="button" class="secondary" id="b-print" data-track="policy-print">Print or save as PDF</button></div>')

    offers = ''.join(
        f'<div class="offer"><h3>{E(o["name"])}</h3><p class="price">{E(o["price"])}</p><p class="muted">{E(o["price_note"])}</p>'
        '<ul>' + ''.join(f'<li>{E(i)}</li>' for i in o['items']) + '</ul></div>' for o in tailored['offers'])
    mail = 'mailto:' + tailored['contact'] + '?subject=' + 'Tailored%20cannabis%20compliance%20policies'

    body = (
        '<p class="lead">__LANDING_INTRO__</p>'
        + step_flow([('Which written policies each license needs', 'checklist', '#needs'), ('Build free draft policies', 'form', '#builder'),
                     ('Policies fitted to your business', 'briefcase', '#tailored')],
                    'Getting your written policies in place, in three steps', accent='#a90000')
        + '<section id="needs" aria-labelledby="needs-h"><h2 id="needs-h">Which written policies each license needs</h2>'
          '<p>Ohio&#39;s cannabis rules require each licensee to keep written policies and procedures, have them on hand for the '
          'Division of Cannabis Control, and train staff on them. This table lists the main ones and the rule behind each.</p>'
        + table + '<h3>Sources</h3>' + src_list + '</section>'
        + '<section id="builder" aria-labelledby="builder-h"><h2 id="builder-h">Build free draft policies</h2>'
          '<p>Fill in a few details and get draft policies with your business name, people and rules filled in. The anything-of-value '
          'policy comes out complete. The others come out as an outline of what the rule expects, with blanks for how you actually '
          'do it. Download them as a Word document and edit from there.</p>'
          '<p class="muted">A starting point, not legal advice. Check each rule as it reads today and have counsel review a policy before '
          'you adopt it.</p>' + form
        + '<p>Want full procedures instead of outlines, or another state? The Reefer&#39;s free builder writes complete policies for every license type in '
          f'{len(list((ROOT / "data/compliance/states").glob("*.json")))} cannabis programs, Ohio included, plus hemp businesses in the states without one: <a href="https://the-reefer.com/cannabis-compliance-templates.html?state=OH">the-reefer.com policy builder</a> · '
          '<a href="https://the-reefer.com/ohio-cannabis-compliance.html">Ohio rules in plain words</a>.</p>'
          '<p><strong>Required from January 1, 2027:</strong> the anything-of-value rule, OAC 1301:18-9-07, in plain words with a checklist and the same full policy to fill in: '
          '<a href="https://the-reefer.com/ohio-anything-of-value-policy.html">Ohio anything-of-value policy</a>.</p></section>'
          '<section id="buy-sell"><h2>Buying or selling an Ohio license?</h2><p>'
          '<a href="https://the-reefer.com/ohio-cannabis-license-transfer.html">Who has to approve the sale of an Ohio cannabis business, what it costs and what can’t move</a> · '
          '<a href="https://the-reefer.com/cannabis-licenses-for-sale.html?state=OH">Licenses for sale and wanted</a>.</p></section>'
        + '<section id="tailored" aria-labelledby="tailored-h"><h2 id="tailored-h">Policies fitted to your business</h2>'
          f'<p>If you would rather have policies written around your own licenses, people and systems, {E(tailored["by"])} does this. '
          f'{E(tailored["background"])}</p><div class="offers">' + offers + '</div>'
          f'<p>To start, email <a href="{E(mail)}" data-track="policy-tailored-email">{E(tailored["contact"])}</a> with your license type '
          f'and number of sites. {E(tailored["billing"])}</p><p class="muted">{E(tailored["fine_print"])}</p>'
          '<p>Getting ready for a bank? See <a href="https://travisvought.com/banking/">cannabis banking under FinCEN&#39;s 2026 '
          'guidance</a> and the free <a href="assessment.html">business self-check</a>.</p></section>'
    )
    js = ((ROOT / 'assets/compliance-docx.js').read_text() + ';const POL=' + json.dumps(pol).replace('<', '\\u003c') + ';const AOV=' + json.dumps(aov).replace('<', '\\u003c') + ';'
          + (ROOT / 'assets/policy-builder.js').read_text())
    js = re.sub(r'</(?=(?:html|head|body|title|style|script|main)\b)', r'<\\/', js, flags=re.I)  # no closing tag inside the inline script, so the page builder and the browser read it whole
    for tag in ('<html', '<head', '<body', '<title', '<style', '<meta', '<script'):
        assert tag not in js.lower(), f'{tag} inside the builder script would be read as part of the page'
    page = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            'initial-scale=1"><title>' + TITLE + '</title><style>' + STYLE + '__VHG_CSS__</style></head><body><main>__VHG_BRAND__<h1>'
            + TITLE + '</h1>' + body + '</main><script>' + js + '</script></body></html>')
    OUT.write_text(brand_page(with_css(page), NAME))


if __name__ == '__main__':
    main()
