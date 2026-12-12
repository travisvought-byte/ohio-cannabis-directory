"""Look at how the Illinois General Assembly shows witness slips, to write the Illinois adapter. Prints robots.txt
rules, link patterns and table headers only (no names), because Actions logs are public. Temporary."""
import re
import urllib.robotparser

from pipeline.bill_positions import fetch, UA

HEARING = 'https://ilga.gov/House/hearings/details/3057/23137'


def main():
    rp = urllib.robotparser.RobotFileParser('https://ilga.gov/robots.txt')
    try:
        text = fetch('https://ilga.gov/robots.txt').decode('utf-8', 'replace')
        print('robots.txt:', ' | '.join(l.strip() for l in text.splitlines() if l.strip())[:1500])
        rp.parse(text.splitlines())
    except Exception as e:
        print('robots.txt failed:', e)
        return
    if not rp.can_fetch(UA, HEARING):
        print('robots.txt bars the hearing page; stopping')
        return
    page = fetch(HEARING).decode('utf-8', 'replace')
    links = sorted(set(re.findall(r'href="([^"]*(?:itness|lip)[^"]*)"', page, re.I)))
    print('witness links:', links[:20])
    for href in links[:3]:
        url = href if href.startswith('http') else 'https://ilga.gov' + ('' if href.startswith('/') else '/') + href
        if not rp.can_fetch(UA, url):
            print('barred by robots:', url)
            continue
        try:
            sub = fetch(url).decode('utf-8', 'replace')
        except Exception as e:
            print('failed', url, e)
            continue
        heads = re.findall(r'<th[^>]*>(.*?)</th>', sub, re.S | re.I)
        print('page', url, 'bytes', len(sub), 'headers', [re.sub(r'<[^>]+>|\s+', ' ', h).strip() for h in heads][:20])
        print('  links', sorted(set(re.findall(r'href="([^"]*(?:itness|lip|export|csv|pdf|page)[^"]*)"', sub, re.I)))[:20])
        print('  rows', len(re.findall(r'<tr', sub, re.I)))


if __name__ == '__main__':
    main()
