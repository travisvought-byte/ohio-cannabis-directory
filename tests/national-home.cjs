// the-reefer.com home: picking a state answers "is it legal here?" on the spot, and only Go or a link leaves the page.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{JSDOM}=require('jsdom');
const html=fs.readFileSync(path.join(__dirname,'..','national/index.html'),'utf8');
const perm=JSON.parse(fs.readFileSync(path.join(__dirname,'..','data/state-permissions.json'),'utf8'));
const dom=new JSDOM(html,{url:'https://the-reefer.com/',runScripts:'dangerously'});const w=dom.window,d=w.document;
const j=d.getElementById('state-jump'),box=d.getElementById('quick');assert(box.hidden,'nothing shows before a state is picked');
j.value='ohio.html';j.dispatchEvent(new w.Event('change'));assert(!box.hidden);assert.equal(w.location.pathname,'/','choosing a state does not leave the page');
const oh=perm.answers.find(a=>a.state==='OH'&&a.question==='adult-use');assert(box.textContent.includes('Ohio at a glance'));assert(box.textContent.includes(oh.short));
assert(box.querySelector('a.go[href="ohio.html"]'));assert(box.querySelector('a[href="https://ohioweed.org/locations.html"]'));assert(box.querySelectorAll('a.qs').length>=3,'each answer links its source');
for(const a of box.querySelectorAll('a.qs'))assert.match(a.getAttribute('href'),/^https:\/\//);
j.value='idaho.html';j.dispatchEvent(new w.Event('change'));const id=perm.answers.find(a=>a.state==='ID'&&a.question==='adult-use');assert(box.textContent.includes(id.short));assert(!box.querySelector('a[href*="ohioweed"]'));
j.value='';j.dispatchEvent(new w.Event('change'));assert(box.hidden);
dom.window.close();console.log('PASS national home: a picked state shows its reviewed answers with sources, and Go opens its guide');
