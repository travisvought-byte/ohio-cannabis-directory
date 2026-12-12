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


def california():
    """Table layout of the California Legislature's pubinfo database, and the member files of the 2025 archive."""
    import io
    import zipfile
    from pipeline.bill_positions import RangeFile
    base = 'https://downloads.leginfo.legislature.ca.gov/'
    try:
        z = zipfile.ZipFile(io.BytesIO(fetch(base + 'pubinfo_load.zip')))
        for info in z.infolist():
            text = z.read(info).decode('utf-8', 'replace')
            if info.filename.lower().endswith('.sql') and any(t in text.lower() for t in ('bill_tbl', 'vote', 'motion', 'analysis', 'location_code', 'legislator')):
                print('==', info.filename); print(text[:2500])
            else:
                print('-- member', info.filename, info.file_size)
    except Exception as e:
        print('pubinfo_load failed:', e)
    try:
        z = zipfile.ZipFile(RangeFile(base + 'pubinfo_2025.zip'))
        for info in z.infolist():
            if not info.filename.lower().endswith('.lob'):
                print('2025 member', info.filename, info.file_size, info.compress_size, info.compress_type)
        lobs = [i for i in z.infolist() if i.filename.lower().endswith('.lob')]
        print('2025 lob files', len(lobs), sorted({i.filename.split('/')[-1].split('_')[0] for i in lobs})[:10])
        for name in ('BILL_DETAIL_VOTE_TBL.dat', 'BILL_ANALYSIS_TBL.dat', 'BILL_MOTION_TBL.dat', 'LOCATION_CODE_TBL.dat'):
            hit = [i for i in z.infolist() if i.filename.upper().endswith(name.upper())]
            if hit and hit[0].compress_type != 9:
                with z.open(hit[0]) as f:
                    line = f.readline().decode('utf-8', 'replace')
                print('first line of', name, ':', line[:400].replace('\t', ' <TAB> ') if 'LEGISLATOR' not in name else len(line))
    except Exception as e:
        print('pubinfo_2025 failed:', e)


if __name__ == '__main__':
    main()
    california()
