"""Mississippi Medical Cannabis Program (MSDH): the Business Search list.

MSDH's Businesses page says the lists of registered dispensaries, cultivators and other
establishments are on the Business Search page (fetch.url). That page carries the whole list in
the page itself: its Drupal settings JSON holds search_business.jsonData, a JSON string with every
record, which the page's script draws as a table (its "Download (.csv)" button works only in a
browser). No form is submitted and no search is run; the list comes with the page.

Returns the records exactly as published, as JSON (fetch.ext "json"). Fails rather than return
part of the list when the page says it holds more records than it carries.
"""
import json
import re

SETTINGS = re.compile(r'<script\b[^>]*data-drupal-selector="drupal-settings-json"[^>]*>(.*?)</script>', re.S)


def fetch(spec, get):
    body, _ = get(spec['url'])
    match = SETTINGS.search(body.decode('utf-8', 'replace'))
    if not match:
        raise RuntimeError('no Drupal settings on the Business Search page (the page may have changed)')
    try:
        data = json.loads(json.loads(match.group(1))['search_business']['jsonData'])
    except (KeyError, TypeError, ValueError) as err:
        raise RuntimeError(f'Business Search page has no readable list ({err}); the page may have changed') from err
    if not data.get('success'):
        raise RuntimeError(f'Business Search list reports an error: {data.get("errorMessage")!r}')
    records = data.get('records') or []
    if data.get('hasNextPage') or data.get('totalRecords') != len(records):
        raise RuntimeError(f'Business Search page carries {len(records)} of {data.get("totalRecords")} records')
    return json.dumps(records).encode(), 'json'
