"""Temporary and read-only: save raw samples of state legislatures' own public vote pages, files and data feeds,
so no-key roll-call pullers can be written against the real layout. Checks each host's robots.txt first and skips
any path it disallows. Removed once the pullers exist."""
import json
import os
import pathlib
import time
import urllib.error
import urllib.request
import urllib.robotparser
from urllib.parse import urlsplit

UA = 'the-reefer.com public-record directory (state cannabis votes)'
OUT = pathlib.Path('probe-out')
P = [
    # New York Assembly (nysenate.gov refused Actions requests with 403)
    ('NY', 'https://nyassembly.gov/leg/?default_fld=&leg_video=&bn=A01248&term=2021&Summary=Y&Actions=Y&Committee%26nbspVotes=Y&Floor%26nbspVotes=Y'),
    ('NY', 'https://nyassembly.gov/leg/?default_fld=&leg_video=&bn=S00854&term=2021&Committee%26nbspVotes=Y&Floor%26nbspVotes=Y'),
    ('NY', 'https://nyassembly.gov/leg/?sh=list&term=2021&q=cannabis'),
    ('NY', 'https://nyassembly.gov/mem/'),
    # South Dakota
    ('SD', 'https://sdlegislature.gov/api/Sessions'),
    ('SD', 'https://sdlegislature.gov/api/Bills/Session/44'),
    ('SD', 'https://sdlegislature.gov/api/SessionMembers/Session/44'),
    # North Dakota
    ('ND', 'https://ndlegis.gov/api/assemblies.json'),
    ('ND', 'https://ndlegis.gov/api/assembly/68-2023/data/roll_call.json'),
    ('ND', 'https://ndlegis.gov/api/assembly/68-2023/data/bills.json'),
    ('ND', 'https://ndlegis.gov/api/assembly/68-2023/data/members.json'),
    # Montana
    ('MT', 'https://api.legmt.gov/legislators/v1/legislators'),
    ('MT', 'https://api.legmt.gov/bills/v1/bills/search', 'POST', {'sessionIds': [2]}),
    ('MT', 'https://api.legmt.gov/legislators/v1/sessions'),
    ('MT', 'https://archive.legmt.gov/bills/2019/REPORTS/housevotes.csv'),
    # Kansas
    ('KS', 'https://www.kslegislature.gov/li_2022/b2021_22/measures/sb158/'),
    ('KS', 'https://www.kslegislature.gov/li_2022/b2021_22/measures/vote_view/je_20210506153709_197650/'),
    ('KS', 'https://www.kslegislature.gov/api/v1/votes/?limit=3'),
    ('KS', 'https://www.kslegislature.gov/api/v1/legislators/?limit=3'),
    ('KS', 'https://www.kslegislature.gov/li_2018/b2017_18/measures/bills/'),
    # Nebraska
    ('NE', 'https://nebraskalegislature.gov/bills/view_votes.php?KeyID=7036'),
    ('NE', 'https://nebraskalegislature.gov/bills/view_bill.php?DocumentID=43858'),
    ('NE', 'https://nebraskalegislature.gov/bills/search_past.php'),
    # New Hampshire
    ('NH', 'https://www.gc.nh.gov/dynamicdatadump'),
    ('NH', 'https://gc.nh.gov/bill_status/legacy/bs2016/Roll_calls/billstatus_rcdetails.aspx?vs=439&sy=2021&lb=S&lsr=1082&sortoption=&txtsessionyear=2021&txtbillnumber=HB2'),
    ('NH', 'https://gc.nh.gov/nhgcrollcalls/'),
    # Rhode Island
    ('RI', 'https://votes.rilegislature.gov/Votes/Senate'),
    ('RI', 'https://votes.rilegislature.gov/Votes/Senate/Session/20220524'),
    ('RI', 'https://votes.rilegislature.gov/Votes/Senate/Report/14699'),
    # North Carolina
    ('NC', 'https://www.ncleg.gov/Legislation/Bills/ByKeyword/2021/All/RSS'),
    ('NC', 'https://www.ncleg.gov/Legislation/Votes/RollCallVoteHistory/2021/S'),
    ('NC', 'https://www.ncleg.gov/BillLookUp/2021/S711'),
    # Nevada
    ('NV', 'https://www.leg.state.nv.us/App/NELIS/REL/81st2021/Bill/GetBillVotes?billKey=7395&voteTypeId=3'),
    ('NV', 'https://www.leg.state.nv.us/App/NELIS/REL/81st2021/HomeBill/BillsTab?selectedTab=List&Filters.PageSize=2147483647'),
    ('NV', 'https://www.leg.state.nv.us/App/Legislator/A/Assembly/81st2021'),
    # Arkansas
    ('AR', 'https://www.arkleg.state.ar.us/Bills/ViewBills?type=HB&ddBienniumSession=2021%2F2021R&start=0'),
    ('AR', 'https://www.arkleg.state.ar.us/Bills/Detail?id=HB1525&ddBienniumSession=2021%2F2021R'),
    ('AR', 'https://www.arkleg.state.ar.us/Bills/Votes?id=HB1525&rcs=2742&chamber=House&ddBienniumSession=2021%2F2021R'),
    # Virginia (legacy LIS)
    ('VA', 'https://legacylis.virginia.gov/cgi-bin/legp604.exe?ses=211&typ=bil&val=sb1406'),
    ('VA', 'https://legacylis.virginia.gov/cgi-bin/legp604.exe?ses=201&typ=vot&val=HV0714'),
    ('VA', 'https://legacylis.virginia.gov/cgi-bin/legp604.exe?ses=211&typ=lst&val=1'),
    # Colorado
    ('CO', 'https://leg.colorado.gov/bill_votes/11872'),
    ('CO', 'https://leg.colorado.gov/bills/sb24-076'),
    # Pennsylvania
    ('PA', 'https://www.palegis.us/house/roll-calls/summary?sessYr=2023&sessInd=0&rcNum=500'),
    ('PA', 'https://www.palegis.us/house/roll-calls/bybill?sessYr=2023&sessInd=0&billBody=H&billType=B&billNum=1'),
    # Mississippi
    ('MS', 'https://billstatus.ls.state.ms.us/2022/pdf/all_measures/allmsrs.xml'),
    ('MS', 'https://billstatus.ls.state.ms.us/2022/pdf/history/SB/SB2095.xml'),
    # Kentucky
    ('KY', 'https://apps.legislature.ky.gov/record/23RS/hb360/vote_history.pdf'),
    ('KY', 'https://apps.legislature.ky.gov/record/23rs/1105.html'),
    # West Virginia
    ('WV', 'https://www.wvlegislature.gov/legisdocs/2017/RS/votes/house/00357.pdf'),
    ('WV', 'https://www.wvlegislature.gov/Bill_Status/Bills_history.cfm?input=386&year=2017&sessiontype=RS&btype=bill'),
    # Florida
    ('FL', 'https://www.flsenate.gov/Session/Bill/2017A/8A'),
    # Iowa
    ('IA', 'https://www.legis.iowa.gov/legislation/findLegislation/floorVotes?ga=90&chamberID=H'),
    # Missouri House
    ('MO', 'https://documents.house.mo.gov/XMLPastExports.html'),
    # Delaware
    ('DE', 'https://legis.delaware.gov/rss/RssFeeds/RollCallsByLegislation?legislationId=47181'),
    # Wyoming, Idaho, New Mexico, Maryland, Oklahoma Senate, Louisiana, Massachusetts
    ('WY', 'https://wyoleg.gov/LsoService/api/legislator/2021/H'),
    ('ID', 'https://legislature.idaho.gov/sessioninfo/2023/legislation/minidata/'),
    ('NM', 'https://www.nmlegis.gov/Sessions/21%20Regular/votes/'),
    ('MD', 'https://mgaleg.maryland.gov/2021RS/misc/billsmasterlist/legislation.json'),
    ('OK', 'https://oksenate.gov/senate-votes'),
    ('LA', 'https://legis.la.gov/legis/BillInfo.aspx?s=19RS&b=HB358'),
    ('MA', 'https://malegislature.gov/api/GeneralCourts/192/Branches/Senate/RollCalls'),
    ('SD', 'https://sdlegislature.gov/api/Votes/1'),
    ('NC', 'https://www.ncleg.gov/Legislation/Votes/RollCallVoteTranscript/2021/S/500'),
]

robots = {}


def allowed(url):
    p = urlsplit(url)
    base = f'{p.scheme}://{p.netloc}'
    if base not in robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            with urllib.request.urlopen(urllib.request.Request(base + '/robots.txt', headers={'User-Agent': UA}),
                                        timeout=30) as r:
                body = r.read().decode('utf-8', 'replace')
            rp.parse(body.splitlines())
            note = body
        except urllib.error.HTTPError as e:
            rp.parse([]) if e.code in (404, 410) else rp.parse(['User-agent: *', 'Disallow: /'])
            note = f'HTTP {e.code}'
        except Exception as e:  # noqa: BLE001
            rp.parse([])
            note = f'error {e}'
        robots[base] = (rp, note)
    rp, _ = robots[base]
    return rp.can_fetch(UA, url)


log = []
for i, item in enumerate(P):
    st, url = item[0], item[1]
    method = item[2] if len(item) > 2 else 'GET'
    body = json.dumps(item[3]).encode() if len(item) > 3 else None
    d = OUT / st
    d.mkdir(parents=True, exist_ok=True)
    if not allowed(url):
        log.append(f'{st} SKIP robots {url}')
        continue
    req = urllib.request.Request(url, data=body, method=method,
                                 headers={'User-Agent': UA, 'Accept': '*/*', 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            data = r.read()
            ctype = r.headers.get('Content-Type', '')
        ext = 'pdf' if data[:4] == b'%PDF' else 'json' if 'json' in ctype else 'xml' if 'xml' in ctype else 'zip' if data[:2] == b'PK' else 'html'
        (d / f'{i:03d}.{ext}').write_bytes(data)
        log.append(f'{st} {i:03d}.{ext} {len(data)} bytes {ctype} {url}')
    except Exception as e:  # noqa: BLE001
        log.append(f'{st} FAIL {e} {url}')
    time.sleep(1)

for base, (_, note) in robots.items():
    (OUT / 'robots').mkdir(exist_ok=True)
    (OUT / 'robots' / (urlsplit(base).netloc + '.txt')).write_text(note)
(OUT / 'log.txt').write_text('\n'.join(log))
print('\n'.join(log))
