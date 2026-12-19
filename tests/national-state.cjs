// the-reefer.com state pages: the answer box gives the key limits up top, each the state's own cited short answer;
// a long store list shows 12 at first on phones, with a button for the rest and a filter over all of them.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{JSDOM}=require('jsdom');
const dir=path.join(__dirname,'..','national');
const perm=JSON.parse(fs.readFileSync(path.join(__dirname,'..','data/state-permissions.json'),'utf8'));
const own=(s,q)=>perm.answers.find(a=>a.state===s&&a.question===q);
const load=(f)=>new JSDOM(fs.readFileSync(path.join(dir,f),'utf8'),{url:'https://the-reefer.com/'+f,runScripts:'dangerously'});

// Every state: the box sits right under the heading and before the store list, and each key fact links its full answer.
for(const [code,name] of Object.entries(perm.jurisdictions)){
  const f=name.toLowerCase().replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'')+'.html';
  const d=new JSDOM(fs.readFileSync(path.join(dir,f),'utf8')).window.document;
  const box=d.querySelector('.answer');assert(box,f+': answer box');
  assert.equal(d.querySelector('h1').nextElementSibling,box,f+': the box comes straight after the heading');
  const dts=[...box.querySelectorAll('.kf dt')].map(x=>x.textContent);
  assert.deepEqual(dts,['Adults 21+','Medical card','How much','Grow at home','Where to use it','Driving'],f);
  for(const [i,q] of ['adult-use','medical','possession','home-grow','public-use','driving'].entries()){
    const dd=box.querySelectorAll('.kf dd')[i],a=dd.querySelector('a.fa');
    assert.equal(a.getAttribute('href'),'#q-'+q,f);assert(d.getElementById('q-'+q),f+': the full answer exists');
    assert.equal(a.textContent,own(code,q).short.replace(/\.$/,''),f+' '+q+': word for word');
    assert(dd.querySelector('.cites a[href^="#source-"]'),f+' '+q+': cited');
  }
  assert.match(box.querySelector('.asof').textContent,/Answers checked [A-Z][a-z]+ \d{1,2}(, \d{4})?( to [A-Z][a-z]+ \d{1,2}, \d{4})?, each/,f);
  const list=d.getElementById('disp-list');if(list)assert(box.compareDocumentPosition(list)&4,f+': box before the store list');
  const ld=JSON.parse(d.querySelector('script[type="application/ld+json"]')?.textContent||'{"@graph":[]}');
  const wp=ld['@graph'].find(n=>n['@type']==='WebPage');if(wp)assert.match(wp.lastReviewed,/^\d{4}-\d{2}-\d{2}$/);
}

// Maryland's long list: 12 first, a button for the rest, the filter searches all of them.
{const dom=load('maryland.html'),w=dom.window,d=w.document,rows=d.querySelectorAll('#disp-list li'),b=d.getElementById('disp-more'),c=d.getElementById('disp-count');
 assert(rows.length>12);const vis=()=>[...rows].filter(r=>!r.hidden).length;
 assert.equal(vis(),12);assert(!b.hidden);assert.equal(c.textContent,`Showing 12 of ${rows.length} stores`);
 const f=d.getElementById('disp-filter');const target=rows[rows.length-1].querySelector('strong').textContent.toLowerCase();
 f.value=target;f.dispatchEvent(new w.Event('input'));assert(!rows[rows.length-1].hidden,'the filter finds a store past the first 12');assert(b.hidden);
 f.value='';f.dispatchEvent(new w.Event('input'));assert.equal(vis(),12);
 b.click();assert.equal(vis(),rows.length);assert(b.hidden);assert.equal(d.activeElement,rows[12],'focus moves to the first new store');}

// Without JavaScript every store shows and no dead button does.
{const d=new JSDOM(fs.readFileSync(path.join(dir,'maryland.html'),'utf8')).window.document;
 assert.equal([...d.querySelectorAll('#disp-list li')].filter(r=>r.hidden).length,0);assert(d.getElementById('disp-more').hidden);}

// The states the OhioWeed.org finder covers link it; only Ohio's says "open now" (only Ohio's state map gives hours).
for(const [f,code,hours] of [['pennsylvania.html','PA',false],['new-york.html','NY',false],['ohio.html','OH',true]]){
  const d=new JSDOM(fs.readFileSync(path.join(dir,f),'utf8')).window.document;
  const links=[...d.querySelectorAll(`a[href="https://ohioweed.org/locations.html?state=${code}"]`)];assert(links.length>=1,f);
  assert.equal(links.some(a=>/open now/i.test(a.closest('p,nav').textContent)),hours,f);
}
console.log('PASS: state pages: answer box with key limits word for word and cited, store list paging and filter, finder links.');
