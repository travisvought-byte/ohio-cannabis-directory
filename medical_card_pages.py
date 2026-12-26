"""A medical card page for each state with a patient guide (December 26, 2026): "<state>-medical-card.html", written for
the person who searches "<state> medical card cost" or "how to get a medical card in <state>".

Nothing here adds a claim. Every fact is the state regulator's own words as data/medical-programs.json records them,
each marked with its numbered source; the legal-status line is the state's answer in data/state-permissions.json with
its citation and review date. A fact the regulator page did not state is named as not stated, never filled in.

The visible questions and the FAQPage data are the same text. Built by build_national.pages(); bn is that module.
"""

FAQ_ROWS = [
    ('fee', 'How much does a medical card cost in {place}?'),
    ('fee_help', 'Is there help with the card fee in {place}?'),
    ('who', 'Who can get a medical card in {place}?'),
    ('card_length', 'How long does a {name} medical card last?'),
    ('caregivers', 'Can a caregiver help a patient in {place}?'),
    ('visitors', 'Can visiting patients use an out-of-state card in {place}?'),
    ('buy', 'Where do patients buy medical cannabis in {place}?'),
]


def page_name(bn, name):
    return f'{bn.slug(name)}-medical-card.html'


def place_of(name):
    return 'the District of Columbia' if name == 'District of Columbia' else name


def page(bn, code, perm, prog, answers, sources):
    names = perm['jurisdictions']
    name = names[code]
    place = place_of(name)
    esc = bn.esc
    cites = bn.Cites(sources)
    own = page_name(bn, name)
    state_page = bn.slug(name) + '.html'
    st = answers.get(code, {})
    adult, med = st.get('adult-use'), st.get('medical')
    medical_only = not adult or adult['status'] != 'allowed'

    body = [f'<p class="crumbs"><a href="index.html">Home</a> › <a href="medical.html">Medical cards</a> › {esc(name)}</p>',
            f'<h1>How to get a medical card in {esc(place)}</h1>',
            bn.for_you(f'Who can get a {esc(name)} medical cannabis card, what it costs, the steps and how long it lasts, '
                       f'from the state’s own pages ({esc(prog["agency"])}). Each fact is numbered to its source below.')]
    short = []
    if prog.get('fee'):
        short.append(f'<strong>Cost:</strong> {esc(prog["fee"]["text"])} {cites.mark([prog["fee"]["source"]])}')
    if prog.get('who'):
        short.append(f'<strong>Who:</strong> {esc(prog["who"]["text"])} {cites.mark([prog["who"]["source"]])}')
    if short:
        body.append('<p class="short">' + '<br>'.join(short) + '</p>')
    # where the card sits in the state's law: the state's own answers, as on its state page
    status = []
    for label, a in (('Adult use', adult), ('Medical use', med)):
        if a:
            status.append(f'<li><strong>{label}:</strong> {esc(a["short"].rstrip("."))}. {esc(a["detail"])} {cites.mark(a["source_ids"])} '
                          f'<span class="muted">checked {bn.long_date(a["reviewed_on"])}</span></li>')
    if status:
        body.append(f'<h2 id="law">Is weed legal in {esc(place)}?</h2><ul>{"".join(status)}</ul>'
                    + ('<p>Only patients in the program can buy here, so the card is the legal way in.</p>' if medical_only and med and med['status'] == 'allowed' else '')
                    + f'<p>Every law question for {esc(place)}, with sources: <a href="{state_page}">{esc(name)} weed laws</a>.</p>')
    if prog.get('note'):
        body.append(f'<p class="mednote">{esc(prog["note"]["text"])} {cites.mark([prog["note"]["source"]])}</p>')
    # the questions people search, answered in the regulator's words; the steps keep their numbered list
    faq, qa = [], []
    if prog.get('steps'):
        q = f'How do I apply for a medical card in {place}?'
        faq.append((q, ' '.join(prog['steps']['items'])))
        qa.append(f'<div class="card" id="steps"><h3>{esc(q)}</h3>' + bn.step_list(prog['steps']['items'])
                  + f'<p class="muted">Steps as the state describes them {cites.mark([prog["steps"]["source"]])}</p></div>')
    for key, q in FAQ_ROWS:
        if prog.get(key):
            q = q.format(place=place, name=name)
            faq.append((q, prog[key]['text']))
            qa.append(f'<div class="card"><h3>{esc(q)}</h3><p>{esc(prog[key]["text"])} {cites.mark([prog[key]["source"]])}</p></div>')
    body.append(f'<h2 id="questions">Questions patients ask</h2>{"".join(qa)}')
    missing = [label.lower() for key, label in bn.MEDICAL_ROWS if not prog.get(key) and key != 'fee_help']
    if missing:
        body.append(f'<p class="muted">Not stated on the state pages we checked: {esc(", ".join(missing))}. Check with the state.</p>')
    body.append('<h2 id="official">Official links</h2><p class="medlinks">'
                + ''.join(f'<a class="pill" href="{esc(l["url"])}" target="_blank" rel="noopener">{esc(l["label"])}</a>' for l in prog['links']) + '</p>')
    body.append('<aside class="next" aria-label="Where to go next"><h2>Where to go next</h2><ul>'
                f'<li><a href="{state_page}">{esc(name)} weed laws: buying, limits, driving, work and record clearing</a></li>'
                '<li><a href="coverage.html">Does Medicaid, Medicare or insurance pay for medical cannabis?</a></li>'
                '<li><a href="medical.html">Medical cards in every state</a></li>'
                '<li><a href="law-medical.html">Every state’s medical program on one page</a></li>'
                '<li><a href="cannabis-veterans.html">Veterans and cannabis</a> · <a href="https://guide.vethomeguard.org/">Veteran Resource Guide</a></li>'
                '<li><a href="https://mobilitytalk.org/">Mobility Talk: free disability help in every state</a></li></ul></aside>')
    body.append('<p class="muted">Summaries of the state regulator’s pages, each numbered to its source. Not medical or legal advice. '
                'A blank fact means the state page we checked did not say.</p>')
    body.append(cites.render())
    first = prog['fee']['text'].split('. ')[0].rstrip('.') if prog.get('fee') else ''
    fee = f' Cost: {first}.' if first and len(first) <= 70 else ''
    desc = f'How to get a medical cannabis card in {place}: who qualifies, the steps and how long it lasts, from the state’s own pages.{fee}'
    if len(desc) > 190:
        desc = f'How to get a medical cannabis card in {place}: who qualifies, the steps, the cost and how long it lasts, from the state’s own pages.'
    title = f'{name} medical card: cost, who qualifies and how to apply'
    faq_ld = {'@type': 'FAQPage', '@id': bn.page_url(own) + '#questions', 'mainEntity': [
        {'@type': 'Question', 'name': q, 'acceptedAnswer': {'@type': 'Answer', 'text': a}} for q, a in faq]}
    ld = [bn.breadcrumbs([('Home', ''), ('Medical cards', 'medical.html')], own, name), faq_ld]
    return bn.shell(title, desc, ''.join(body), own, f'the {name} medical card page', ld=ld)


def pages(bn, perm, medical, answers, sources):
    return {page_name(bn, perm['jurisdictions'][code]): page(bn, code, perm, prog, answers, sources) for code, prog in sorted(medical.items())}


def hub_list(bn, perm, medical):
    """The list on medical.html: every patient guide on its own page."""
    names = perm['jurisdictions']
    items = ''.join(f'<li><a class="pill" href="{page_name(bn, names[c])}">{bn.esc(names[c])} medical card</a></li>'
                    for c in sorted(medical, key=lambda c: names[c]))
    return ('<h2 id="card-pages">Each state’s card on a page of its own</h2><p>Cost, who qualifies, the steps and how long the card lasts, '
            'one state per page.</p><ul class="pills" style="list-style:none;padding:0">' + items + '</ul>')
