"""Reusable physical-location view sourced from canonical locations and state packs."""
from directory_data import ROOT,load_directory,script_json
from directory_brand import brand_page
from public_data import externalize
import html,json,store_hours
OUT=ROOT/'locations.html'
# "Before you go": the state-wide answers already written, sourced and dated for the visitor guides
# (data/columbus.json for Ohio law, data/new-york-city.json for New York State law). Only sections
# that hold for the whole state are used, so a city's own rules never show for the whole state.
BASICS={
 'OH':('columbus.json','https://the-reefer.com/ohio.html',[('buy','Who can buy?','🪪'),('limits','How much?','⚖️'),('where','Where can I use it?','🏠'),('car','In the car?','🚗'),('bring','From another state?','🚫')]),
 'NY':('new-york-city.json','https://the-reefer.com/new-york.html',[('buy','Who can buy?','🪪'),('licensed','Is the store licensed?','✅'),('limits','How much?','⚖️'),('car','In the car?','🚗'),('flying','Taking it out of state?','🚫')]),
 # Pennsylvania has no visitor guide yet: its reviewed state answers (data/state-permissions.json, the same ones its state page shows).
 'PA':('state-permissions.json','https://the-reefer.com/pennsylvania.html',[('buying','Who can buy?','🪪'),('possession','How much?','⚖️'),('adult-use','Without a medical card?','🚫'),('public-use','Where can I use it?','🏠'),('driving','In the car?','🚗')]),
}
# Every state the finder covers keeps its stores on Eastern time; "open now" is worked out on the store's clock.
TIME_ZONES={'OH':'America/New_York','PA':'America/New_York','NY':'America/New_York'}
def basics(code):
 if code not in BASICS:return None
 name,guide,picks=BASICS[code];d=json.loads((ROOT/'data'/name).read_text(encoding='utf-8'))
 if name=='state-permissions.json':
  answers={a['question']:a for a in d['answers'] if a['state']==code};sources={x['id']:x for x in d['sources']};rows=[]
  for qid,label,icon in picks:
   a=answers[qid];rows.append({'id':qid,'label':label,'icon':icon,'answer':a['detail'],'sources':[{'title':sources[i]['title'],'url':sources[i]['url'],'checked':sources[i].get('retrieved_on') or a['reviewed_on']} for i in a['source_ids'] if i in sources]})
  return {'rows':rows,'as_of':max(answers[q]['reviewed_on'] for q,_,_ in picks),'guide':guide}
 sections={s['id']:s for s in d['sections']};sources={s['id']:s for s in d['sources']};city=d['page'].get('crumb','').replace('Visiting ','')
 rows=[]
 for sid,label,icon in picks:
  sec=sections[sid];ids=list(dict.fromkeys(i for p in sec['points'] for i in p.get('source_ids',[])))
  assert city not in sec['short'],(name,sid,'names the city, not the state')
  rows.append({'id':sid,'label':label,'icon':icon,'answer':sec['short'],'sources':[{'title':sources[i]['title'],'url':sources[i]['url'],'checked':sources[i]['checked']} for i in ids]})
 return {'rows':rows,'as_of':d['as_of'],'guide':guide}
def by_place(locations,code,key):
 counts={}
 for l in locations:
  if l['state']==code and l.get(key):counts[l[key]]=counts.get(l[key],0)+1
 return counts
def build_page(data):
 # Referral offices are not dispensaries. Offer only states with licensed or regulator-listed location records.
 listed=lambda l:bool(l.get('license',{}).get('number') or l.get('regulator_listing')) and not l.get('source_listing')
 location_states={l['state'] for l in data['locations'] if listed(l)}
 states=[s for s in data['states'] if s['publication_status'] in ('live','pilot') and s['code'] in location_states]
 codes={s['code'] for s in states};evidence={e['id']:e for e in data['evidence']}
 locations=[dict(l,sources=[evidence[e] for e in l['evidence_ids']]) for l in data['locations'] if l['state'] in codes and listed(l)]
 for location in locations:
  if any(s['claim']=='location-geocode' for s in location['sources']):location['approximate_point']=True
 organizations={o['id']:o for o in data['organizations']}
 for location in locations:
  linked=organizations.get(location.get('contact',{}).get('directory_organization_id'))
  if linked and linked.get('scope')=='public' and 'legacy_record' in linked:
   location['directory_listing']={'id':linked['id'],'name':linked['name']}
 for location in locations:
  week=store_hours.week(location.get('snapshot_hours'))
  if week and any(day is not None for day in week):location['hours_week']=week
 for state in states:
  state['time_zone']=TIME_ZONES.get(state['code'],'America/New_York')
  b=basics(state['code'])
  if b:state['basics']=b
 payload=dict(states=states,locations=locations)
 page=(ROOT/'templates/locations.html').read_text()
 # Ohio is the home market: its source note, count and county and city links are written into the page itself,
 # so people (and search engines) see them before any script runs.
 oh=next((s for s in states if s['code']=='OH'),None)
 if oh and oh.get('location_source'):
  src=oh['location_source']
  page=page.replace('__SOURCE_NOTE__',html.escape(src['description'])).replace('__COUNT_NOTE__',html.escape(src.get('count_note',''))+(f' (<a href="{html.escape(src["count_source_url"])}">source</a>)' if src.get('count_source_url') else ''))
 counties=by_place(locations,'OH','county');cities=by_place(locations,'OH','city')
 top=sorted(cities.items(),key=lambda kv:(-kv[1],kv[0]))[:16]
 link=lambda key,v,n:f'<li><a href="?state=OH&amp;{key}={html.escape(v.replace(" ","+"))}">{html.escape(v)}{" County" if key=="county" else ""}</a> <span class="n">{n}</span></li>'
 browse=('<section class="browse" aria-labelledby="browse-h"><h2 id="browse-h">Browse Ohio dispensaries by place</h2>'
  f'<p class="muted">{sum(counties.values())} map-listed locations in {len(counties)} of Ohio’s 88 counties. The number is how many stores the state’s map lists there.</p>'
  '<h3>Cities with the most locations</h3><ul class="places">'+''.join(link('city',c,n) for c,n in sorted(top))+'</ul>'
  '<details><summary>All counties</summary><ul class="places">'+''.join(link('county',c,n) for c,n in sorted(counties.items()))+'</ul></details>'
  '<p class="muted">Also: <a href="?state=PA">Pennsylvania medical dispensaries</a> · <a href="?state=NY">New York dispensaries</a> · <a href="https://the-reefer.com/">Every state’s cannabis law</a></p></section>')
 page=page.replace('__BROWSE__',browse).replace('<script id="location-data" type="application/json">__DATA__</script>','').replace("JSON.parse(document.getElementById('location-data').textContent)",script_json(payload))
 return brand_page(externalize(page,script_json(payload),payload,'data/public-locations.json'), OUT.name)
def main():OUT.write_text(build_page(load_directory()));print('Built locations.html')
if __name__=='__main__':main()
