"""Michigan Cannabis Regulatory Agency (CRA) license lists, from its Accela Citizen Access search.

The CRA publishes no license file. Its "Verify a License" page sends people to the Accela search
(aca-prod.accela.com/MIMM), where a search with every box left blank lists every license of that
module and the results grid offers "Download results" as a CSV. This reader does exactly that, as a
visitor would: it opens fetch.url (CapHome.aspx for one module), posts the blank search, then posts
the grid's download link and returns the CSV it is given. It reads only that public search, never
signs in, and fails rather than guess when the page no longer reads as expected (no search button,
no download link, or a download that is not a table). Error messages name only the page's control
ids, never row contents.

  fetch.url   the module's CapHome.aspx address (module=Adult_Use or module=Licenses).
"""
import html as htmllib
import re
import urllib.parse

HIDDEN = re.compile(r'<input\b[^>]*\btype=["\']hidden["\'][^>]*>', re.I)
ATTR = re.compile(r'\b(name|value)=(["\'])(.*?)\2', re.I | re.S)
POSTBACK = re.compile(r"__doPostBack\((?:'|&#39;|&quot;)([^'&\"]+)(?:'|&#39;|&quot;)")
EXPORT_URL = re.compile(r'''["'(]([^"'()\s]*Export2CSV\.ashx[^"'()\s]*)''', re.I)
NO_RESULTS = re.compile(r'returned no results|no records found', re.I)


def hidden_fields(page):
    fields = {}
    for tag in HIDDEN.findall(page):
        attrs = {k.lower(): htmllib.unescape(v) for k, _, v in ATTR.findall(tag)}
        if attrs.get('name'):
            fields[attrs['name']] = attrs.get('value', '')
    return fields


def targets(page):
    return sorted(set(POSTBACK.findall(page)))


def postback(request, url, page, target):
    data = hidden_fields(page)
    data.update({'__EVENTTARGET': target, '__EVENTARGUMENT': ''})
    return request(url, data)


def looks_like_csv(body, ctype):
    head = body[:2000].decode('utf-8-sig', 'ignore')
    return 'csv' in ctype.lower() or 'excel' in ctype.lower() or ('<html' not in head.lower() and ',' in head.split('\n', 1)[0])


def fetch(spec, get):
    request = get.session()
    url = spec['url']
    body, _, url = request(url)
    page = body.decode('utf-8', 'ignore')
    search = [t for t in targets(page) if re.search(r'btnNewSearch$|btnSearch$', t)]
    if not search:
        raise RuntimeError(f'no search button on {url}; postback controls: {targets(page)[:40]}')
    body, _, url = postback(request, url, page, search[0])
    page = body.decode('utf-8', 'ignore')
    if NO_RESULTS.search(page):
        raise RuntimeError('the blank search returned no results')
    export = [t for t in targets(page) if re.search(r'export', t, re.I)]
    if not export:
        raise RuntimeError(f'no download link after the search; postback controls: {targets(page)[:60]}')
    body, ctype, final = postback(request, url, page, export[0])
    if not looks_like_csv(body, ctype):
        page = body.decode('utf-8', 'ignore')
        link = EXPORT_URL.search(page)
        if not link:
            raise RuntimeError(f'the download link gave a page, not a file ({ctype}); postback controls: {targets(page)[:40]}')
        body, ctype, final = request(urllib.parse.urljoin(final, htmllib.unescape(link.group(1))))
        if not looks_like_csv(body, ctype):
            raise RuntimeError(f'the download did not read as a table ({ctype})')
    return body, 'csv'
