"""One form for corrections, listing requests, sponsors and events (owner direction, December 9, 2026).

Every "suggest a correction", "get listed", "sponsor" and "add an event" link on The Reefer and the
Ohio pages points here. The form saves to the shared "Website submissions (all sites)" Wix form on
vethomeguard.org through assets/site-forms.js, so nothing depends on the visitor's email app. If the
form service can't be reached, the script opens an email with the answers filled in instead.
"""
import weed_santa

NAME = 'send.html'

# (hash, label, hint): the hint names what the old prefilled email asked for, so nothing is lost.
KINDS = [
    ('correction', 'Fix something on a page',
     'Which page or state, what is wrong or missing, and the source that shows it.'),
    ('listing', 'Get an organization listed',
     'Who you help (patients, veterans, legal aid, business), the states you serve, and a contact person.'),
    ('sponsor', 'Sponsor or advertise',
     'Your license and state if you hold one, the states you want to reach, and what you would like the spot to say.'),
    ('listing-update', 'Ohio directory: add or correct a listing',
     'The organization or its listing link, the addition or correction, and the website or source.'),
    ('relationship-update', 'Ohio directory: who works with whom',
     'Both organizations, how they work together, and the source that shows it.'),
    ('event', 'Add an Ohio cannabis event',
     'Event name, date and time, venue with city and county, organizer, the official event or registration link, '
     'audience and age rules, and the cost if any.'),
    ('other', 'Something else', 'Tell us what you need.'),
]

CSS = ('.send-form{max-width:640px}.send-form select,.send-form input,.send-form textarea{width:100%;box-sizing:border-box}'
       '.send-form textarea{min-height:9em}.send-status{font-weight:600;margin-top:12px}')


def page(nat):
    esc = nat.esc

    def field(fid, label, kind='text', required=False, auto='', hint='', extra=''):
        req = ' required aria-required="true"' if required else ''
        star = ' <span class="req">(required)</span>' if required else ' <span class="hint">(optional)</span>'
        h = f'<span class="hint" id="{fid}-hint">{esc(hint)}</span>' if hint else ''
        desc = f' aria-describedby="{fid}-hint"' if hint else ''
        ac = f' autocomplete="{auto}"' if auto else ''
        return (f'<div class="field"><label for="{fid}">{esc(label)}{star}{h}</label>'
                f'<input type="{kind}" id="{fid}" name="{fid}" data-label="{esc(label)}"{req}{desc}{ac}{extra}></div>')

    opts = ''.join(f'<option value="{k}" data-hash="{k}" data-hint="{esc(h)}">{esc(lab)}</option>' for k, lab, h in KINDS)
    first_hint = KINDS[0][2]
    body = ['<p class="crumbs"><a href="index.html">Home</a> › Send us a note</p>',
            '<h1>Send a correction, listing or event</h1>',
            '<div class="needs">'
            f'<div class="need"><span class="ni" aria-hidden="true">{nat.icon("check")}</span><strong>Fix a page</strong><span>A rule, fee, address or link that is out of date.</span></div>'
            f'<div class="need"><span class="ni" aria-hidden="true">{nat.icon("form")}</span><strong>Get listed</strong><span>Free, for groups, businesses and events that serve people who use cannabis.</span></div>'
            f'<div class="need"><span class="ni" aria-hidden="true">{nat.icon("link")}</span><strong>Add an event</strong><span>Link the organizer’s own event page.</span></div></div>',
            '<p class="lede">Tell us what to fix or add. Your note goes straight to Travis Vought at Veteran Home Guardians, '
            'who keeps this site and the Ohio directory. Every change is confirmed with a source before it goes live. '
            'Listing is free, and no one can pay for placement.</p>',
            '<form class="ws-form send-form" id="send" data-siteform="The Reefer and Ohio directory" '
            'data-thanks="Thank you. We got it, and we will confirm it with a source before anything changes.">',
            '<div class="field"><label for="send-kind">What is this about <span class="req">(required)</span></label>'
            f'<select id="send-kind" name="send-kind" data-label="What is this about" data-hash-select required aria-required="true">{opts}</select></div>',
            '<div class="field"><label for="send-details">The details <span class="req">(required)</span>'
            f'<span class="hint" id="send-hint" data-hint-text>{esc(first_hint)}</span></label>'
            '<textarea id="send-details" name="details" data-label="Details" data-hint-target required aria-required="true" aria-describedby="send-hint"></textarea></div>',
            field('send-place', 'Page, state or city it is about', extra=' data-field="place"'),
            field('send-web', 'Website or source link', 'url', auto='url', extra=' data-field="website" inputmode="url"'),
            field('send-name', 'Your name', auto='name', extra=' data-field="name"'),
            field('send-org', 'Organization', auto='organization', extra=' data-field="organization"'),
            field('send-email', 'Your email', 'email', auto='email', hint='So we can answer you.', extra=' data-field="email"'),
            field('send-phone', 'Phone', 'tel', auto='tel', extra=' data-field="phone"'),
            '<button type="submit">Send</button>',
            '<p class="send-status" data-form-status role="status" aria-live="polite">'
            'Sending saves your note straight to Veteran Home Guardians. If that ever fails, your email app opens with your answers filled in instead.</p>',
            '</form>',
            f'<p class="muted">Prefer email? <a href="mailto:{esc(nat.EMAIL)}">{esc(nat.EMAIL)}</a>. '
            'See <a href="privacy.html#typing">what happens to what you send</a>.</p>',
            '<script src="../assets/site-forms.js?v=20261209"></script>']
    return nat.shell('Send a correction, listing or event',
                     'Fix something on The Reefer or the Ohio cannabis directory, ask to be listed for free, sponsor a spot, or add an Ohio cannabis event.',
                     ''.join(body), NAME, 'the send page', css=weed_santa.CSS + CSS,
                     ld=[nat.breadcrumbs([('Home', '')], NAME, 'Send a correction, listing or event')])

