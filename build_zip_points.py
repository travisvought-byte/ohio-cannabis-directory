"""ZIP-code center points for the location finder's "nearest to a ZIP" sort.

Downloads one pinned copy of the GeoNames ZIP list (distributed by midwire/free_zipcode_data,
CC BY 3.0), checks its SHA-256, and keeps every field it gives for ZIPs in the states the
location finder publishes. The page loads the file only when someone types a five-digit ZIP.
"""
import csv, hashlib, io, json, urllib.request
from directory_data import ROOT
COMMIT='e00aec159e76335c3d62df70d07e7e207be8f4fc'
URL=f'https://raw.githubusercontent.com/midwire/free_zipcode_data/{COMMIT}/all_us_zipcodes.csv'
SHA='808c04000fe8b1f26271ff4e8546cefdfe4daf1b1e490f507f1c5656ec903d35'
OUT=ROOT/'data/zip-points.json'
def main():
    raw=urllib.request.urlopen(URL,timeout=60).read()
    assert hashlib.sha256(raw).hexdigest()==SHA,'source file changed; review it before updating SHA'
    states=sorted({l['state'] for l in json.loads((ROOT/'data/public-locations.json').read_text())['locations']})
    zips={}
    for r in csv.DictReader(io.StringIO(raw.decode('utf-8'))):
        if r['state'] in states and r['lat'] and r['lon']:
            zips[r['code']]=[round(float(r['lat']),5),round(float(r['lon']),5),r['city'],r['state'],r['county'],r['area_code']]
    out={'source':'GeoNames, distributed by midwire/free_zipcode_data','source_url':URL,'source_sha256':SHA,'license':'CC BY 3.0',
         'fields':['lat','lon','city','state','county','area_code'],'states':states,
         'note':'ZIP-code center points; distances from them are approximate straight-line miles.','zips':dict(sorted(zips.items()))}
    OUT.write_text(json.dumps(out,separators=(',',':'))+'\n');print(f'Wrote {len(zips)} ZIP points for {", ".join(states)}')
if __name__=='__main__':main()
