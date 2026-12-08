"""Pull a fresh Ohio dispensary snapshot from the state's own map service, then import it.

Runs in GitHub Actions (the state map is reached from GitHub's servers). Every field the map
publishes is kept in data/sources/ohio-dispensaries.json; import_locations.py decides what the
directory uses. A failed or partial pull changes nothing.

    python refresh_ohio_locations.py            # pull, compare, import
    python refresh_ohio_locations.py --dry-run  # pull and compare only
"""
import json,os,re,sys,urllib.parse,urllib.request
from datetime import date,datetime,timezone
from directory_data import ROOT
from import_locations import SOURCE,import_snapshot

PAGE=1000

def get(url,params):
 req=urllib.request.Request(url+'?'+urllib.parse.urlencode(params),headers={'User-Agent':'ohio-cannabis-directory source refresh (+https://the-reefer.com)'})
 with urllib.request.urlopen(req,timeout=60) as r:return json.load(r)

def pull(source_url):
 layer=get(source_url,{'f':'json'})
 if layer.get('error'):raise SystemExit('State map layer error: '+json.dumps(layer['error']))
 features=[];offset=0;first=None
 while True:
  page=get(source_url+'/query',{'where':'1=1','outFields':'*','returnGeometry':'false','orderByFields':'objectid','resultOffset':offset,'resultRecordCount':PAGE,'f':'json'})
  if page.get('error'):raise SystemExit('State map query error: '+json.dumps(page['error']))
  first=first or page
  features+=page.get('features',[])
  if not page.get('exceededTransferLimit') or not page.get('features'):break
  offset+=len(page['features'])
 count=get(source_url+'/query',{'where':'1=1','returnCountOnly':'true','f':'json'}).get('count')
 if count is not None and count!=len(features):raise SystemExit(f'Incomplete pull: the map reports {count} records, {len(features)} received')
 edited=(layer.get('editingInfo') or {}).get('dataLastEditDate') or (layer.get('editingInfo') or {}).get('lastEditDate')
 updated=datetime.fromtimestamp(edited/1000,timezone.utc).date().isoformat() if edited else None
 return {'features':features,'exceededTransferLimit':False,'objectIdFieldName':first.get('objectIdFieldName','objectid'),'fields':first.get('fields',[])},updated

def compare(old,new):
 a={f['attributes']['user_licen']:f['attributes'] for f in old['response']['features']}
 b={f['attributes']['user_licen']:f['attributes'] for f in new['response']['features']}
 keys=['user_dispe','user_stree','user_city','user_zip','user_phone','hours','user_lic_1','licensetype']
 changed={k:[f for f in keys if a[k].get(f)!=b[k].get(f)] for k in a.keys()&b.keys()}
 return sorted(b.keys()-a.keys()),sorted(a.keys()-b.keys()),{k:v for k,v in sorted(changed.items()) if v}

def describe(data,count,retrieved,updated):
 state=next(s for s in data['states'] if s['code']=='OH');src=state['location_source']
 when=date.fromisoformat(retrieved).strftime('%B %-d, %Y')
 src['description']=re.sub(r'snapshot retrieved [A-Z][a-z]+ \d{1,2}, \d{4}',f'snapshot retrieved {when}',src['description'])
 src['description']=re.sub(r'(The source update date|The map service reports)[^.]*\.',(f'The map service reports its data last edited {date.fromisoformat(updated).strftime("%B %-d, %Y")}; completeness is unknown.' if updated else 'The source update date and completeness are unknown.'),src['description'])
 src['count_note']=re.sub(r'Map snapshot:.*$',f'Map snapshot ({when}): {count} records.',src['count_note'])

def main(argv):
 old=json.loads(SOURCE.read_text());response,updated=pull(old['source_url'])
 snap=dict(old,retrieved_on=os.environ.get('RETRIEVED_ON') or date.today().isoformat(),source_updated_on=updated,response=response)
 added,removed,changed=compare(old,snap)
 lines=[f"Ohio state map: {len(response['features'])} records (was {len(old['response']['features'])}). Data last edited: {updated or 'not reported'}.",
        f"New licenses: {', '.join(added) or 'none'}",f"No longer on the map: {', '.join(removed) or 'none'}",
        f"Changed: {len(changed)}"]+[f"+ {a['user_licen']}: {a.get('user_dispe')}, {a.get('user_city')}, license type {a.get('licensetype')}" for f in snap['response']['features'] for a in [f['attributes']] if a['user_licen'] in added]+[f"- {k}: {', '.join(v)}" for k,v in list(changed.items())[:40]]
 print('\n'.join(lines))
 if os.environ.get('GITHUB_STEP_SUMMARY'):open(os.environ['GITHUB_STEP_SUMMARY'],'a').write('\n'.join(lines)+'\n')
 if '--dry-run' in argv:return
 data=json.loads((ROOT/'data/directory.json').read_text())
 count=import_snapshot(data,snap)  # raises on a partial feed, duplicate licenses or a change to a reviewed correction/contact
 describe(data,count,snap['retrieved_on'],updated)
 SOURCE.write_text(json.dumps(snap,indent=2)+'\n')
 (ROOT/'data/directory.json').write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
 print(f'Imported {count} locations.')

if __name__=='__main__':main(sys.argv[1:])
