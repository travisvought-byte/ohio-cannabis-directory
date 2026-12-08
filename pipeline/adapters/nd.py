"""North Dakota Department of Health and Human Services (HHS), Medical Marijuana Program: the
Dispensary Locations page.

The page lists each registered dispensary as its own text block (no table), each laid out the same
way: a heading with the city, a heading with the dispensary's name, then paragraphs with the street
address, the phone number and a link to the dispensary's website, and a "Store Hours" heading with
the hours. This reader takes every such block from the page at fetch.url and returns one JSON row
per dispensary with the page's own wording: "City", "Dispensary", "Address" (the street line as
printed), "Phone", "Website" (the link's address) and "Store hours" (the lines of the hours
paragraph joined with "; ").

Nothing is submitted. A block that does not have exactly one city heading, one name heading, one
street line and one phone number fails the fetch rather than shift a field into the wrong column,
and so does a page with no blocks at all.
"""
import json
import re

import lxml.html

PHONE = re.compile(r'^\(?\d{3}\)?[\s.-]*\d{3}[\s.-]*\d{4}$')


def _text(el):
    return ' '.join(el.text_content().split())


def _lines(el):
    """A paragraph's lines, split at its <br> tags."""
    for br in el.iter('br'):
        br.tail = '\n' + (br.tail or '')
    return [' '.join(line.split()) for line in el.text_content().split('\n') if line.strip()]


def dispensaries(body):
    doc = lxml.html.fromstring(body)
    article = doc.xpath('//article')
    if len(article) != 1:
        raise RuntimeError(f'expected one <article> on the Dispensary Locations page, found {len(article)}')
    blocks = article[0].xpath('.//div[contains(@class, "field--name-field-wysiwyg-text")]')
    rows = []
    for block in blocks:
        h2, h3 = block.xpath('./h2'), block.xpath('./h3')
        if not h2 and not h3:
            continue  # a block of plain text, not a dispensary
        if len(h2) != 1 or len(h3) != 1:
            raise RuntimeError(f'a dispensary block has {len(h2)} city headings and {len(h3)} name headings: {_text(block)[:120]!r}')
        row = {'City': _text(h2[0]), 'Dispensary': _text(h3[0])}
        streets, phones, links, hours, in_hours = [], [], [], [], False
        for el in block:
            tag = el.tag.lower() if isinstance(el.tag, str) else ''
            if tag in ('h2', 'h3'):
                continue
            if tag == 'h4':
                if not re.search(r'hours', _text(el), re.I):
                    raise RuntimeError(f'unexpected heading {_text(el)!r} in the block for {row["Dispensary"]}')
                in_hours = True
                continue
            if tag != 'p':
                raise RuntimeError(f'unexpected <{tag}> in the block for {row["Dispensary"]}')
            text = _text(el)
            if not text:
                continue
            if in_hours:
                hours.extend(_lines(el))
            elif el.xpath('.//a[@href]'):
                a = el.xpath('.//a[@href]')[0]
                links.append(a.get('href'))
            elif PHONE.match(text):
                phones.append(text)
            else:
                streets.append(text)
        if len(streets) != 1 or len(phones) != 1 or len(links) > 1:
            raise RuntimeError(f'the block for {row["Dispensary"]} in {row["City"]} has {len(streets)} street lines, '
                               f'{len(phones)} phone numbers and {len(links)} links: {_text(block)[:160]!r}')
        row['Address'] = streets[0]
        row['Phone'] = phones[0]
        if links:
            row['Website'] = links[0]
        if hours:
            row['Store hours'] = '; '.join(hours)
        rows.append(row)
    if not rows:
        raise RuntimeError('no dispensary blocks read from the Dispensary Locations page (the page may have changed)')
    return rows


def fetch(spec, get):
    body, _ = get(spec['url'])
    rows = dispensaries(body)
    return json.dumps(rows, ensure_ascii=False, indent=1).encode('utf-8'), 'json'
