"""Texas Department of Public Safety (DPS), Texas Compassionate Use Program (TCUP): the licensed
dispensing organizations DPS lists on its Licensed Dispensaries page (fetch.url).

The page is not a table, so the html reader cannot take it. In the page body, under a heading
paragraph such as "Current Active Licensed Dispensaries:", each organization is one paragraph:
its name (sometimes followed by a note in brackets, for example "(formerly Cansortium Texas)" or
"(Surterra Texas LLC, d/b/a goodblend)"), then "License #0004", an email link and a website link,
separated by line breaks. This reader splits each paragraph into columns:

  Listed under              the heading the paragraph sits under, without its colon
  Dispensing Organization   the name as printed, without the bracketed note
  Formerly                  from a note "formerly X"
  Legal Name, d/b/a         from a note "X, d/b/a Y"
  Note                      any other bracketed note, as printed
  License Number            the digits after "License #"
  Email                     the mailto addresses (the source map sends them to "private")
  Website                   the website link as DPS prints it (the link text: DPS's link targets
                            are wrapped in e-mail security redirects such as urldefense.com)

The page is public and read with the get() passed in; nothing is submitted. A page with no
license paragraph, or a license paragraph with no name, fails loudly rather than returning a
partial list. Returns JSON rows (fetch.ext "json").
"""
import html
import json
import re

BODY = re.compile(r'<div\b[^>]*\bfield--name-body\b[^>]*>(.*?)</div>', re.S)
PARAGRAPH = re.compile(r'<(p|h[1-6])\b[^>]*>(.*?)</\1>', re.S | re.I)
LINE_BREAK = re.compile(r'<br\s*/?>', re.I)
LICENSE = re.compile(r'^License\s*#\s*([A-Za-z0-9-]+)$', re.I)
LINK = re.compile(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', re.S | re.I)
URL_TEXT = re.compile(r'^(https?://|www\.)\S+$', re.I)
NAME_NOTE = re.compile(r'^(?P<name>[^(]+?)\s*\((?P<note>[^)]*)\)$')
FORMERLY = re.compile(r'^formerly\s+(?P<former>.+)$', re.I)
DBA = re.compile(r'^(?P<legal>.+?),?\s+d/?b/?a\s+(?P<dba>.+)$', re.I)


def _text(fragment):
    fragment = re.sub(r'<[^>]+>', ' ', fragment or '')
    return ' '.join(html.unescape(fragment).replace('​', '').split())


def _row(heading, paragraph):
    lines = [t for t in (_text(part) for part in LINE_BREAK.split(paragraph)) if t]
    numbers = [m.group(1) for m in (LICENSE.match(t) for t in lines) if m]
    if len(numbers) != 1 or LICENSE.match(lines[0]):
        raise RuntimeError(f'license paragraph without one name and one license number: {lines!r} (the page may have changed)')
    row = {'Listed under': heading}
    head = NAME_NOTE.match(lines[0])
    row['Dispensing Organization'] = head.group('name') if head else lines[0]
    note = head.group('note').strip() if head else ''
    if note:
        former, dba = FORMERLY.match(note), DBA.match(note)
        if former:
            row['Formerly'] = former.group('former')
        elif dba:
            row['Legal Name'], row['d/b/a'] = dba.group('legal'), dba.group('dba')
        else:
            row['Note'] = note
    row['License Number'] = numbers[0]
    emails, sites = [], []
    for href, label in LINK.findall(paragraph):
        href, label = html.unescape(href).strip(), _text(label)
        if href.lower().startswith('mailto:'):
            emails.append(href[7:].split('?')[0])
        elif URL_TEXT.match(label):
            sites.append(label)
    if emails:
        row['Email'] = '; '.join(emails)
    if sites:
        row['Website'] = '; '.join(sites)
    return row


def fetch(spec, get):
    body, _ = get(spec['url'])
    match = BODY.search(body.decode('utf-8', 'replace'))
    if not match:
        raise RuntimeError('no page body on the Licensed Dispensaries page (the page may have changed)')
    rows, heading = [], None
    for _, inner in PARAGRAPH.findall(match.group(1)):
        text = _text(inner)
        if not text:
            continue
        if re.search(r'License\s*#', text, re.I):
            if heading is None:
                raise RuntimeError('a license paragraph comes before any list heading (the page may have changed)')
            rows.append(_row(heading, inner))
        elif text.endswith(':'):
            heading = text.rstrip(':').strip()
    if not rows:
        raise RuntimeError('no "License #" paragraphs on the Licensed Dispensaries page (the page may have changed)')
    return json.dumps(rows).encode(), 'json'
