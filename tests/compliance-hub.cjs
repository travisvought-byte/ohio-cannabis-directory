// The-reefer.com compliance hub: the policy builder follows state and business type, fills and escapes what is typed,
// shows each state's rule above a policy, and sends nothing anywhere; the lawmaker letter is built in the page.
const assert=require('node:assert/strict'),fs=require('node:fs');const {JSDOM}=require('jsdom');
function open(page,script){
  const dom=new JSDOM(fs.readFileSync('national/'+page,'utf8'),{runScripts:'outside-only',url:'https://example.org/'+page+'?state=CA&type=retail'});
  const w=dom.window;let sent=0;w.fetch=()=>{sent++;return Promise.resolve()};w.navigator.sendBeacon=()=>{sent++;return true};
  w.eval(fs.readFileSync('assets/'+script,'utf8'));return {w,d:w.document,sent:()=>sent};
}
let {w,d,sent}=open('cannabis-compliance-templates.html','compliance-builder.js');
assert.equal(d.getElementById('cb-state').value,'CA','state from the address');
assert(d.querySelector('input[name=type][value=retail]').checked,'type from the address');
const boxes=()=>[...d.querySelectorAll('input[name=pol]')];
assert(boxes().some(b=>b.value==='sales-id'),'retail gets the ID policy');assert(!boxes().some(b=>b.value==='pesticide-ipm'),'retail skips pest control');
assert(d.getElementById('cb-policies').textContent.includes('Required in California'));
assert(boxes().some(b=>b.value==='vendor-gifts'),'California retail gets the gifts and inducements policy');
const ohdoc=fs.readFileSync('national/ohio-cannabis-security-policy.html','utf8');
assert(ohdoc.includes('id="doc"')&&ohdoc.includes('What Ohio requires')&&ohdoc.includes('1301:18')&&!/\{[a-z_]+\}/.test(ohdoc),'Ohio security document carries the rule and has no unfilled fields');
assert(['Approvals, limits and exceptions','People acting for us','Discipline','Who owns each control','Adoption and sign-off','Review schedule','Ohio rules that set the deadlines'].every(h=>ohdoc.includes(h))&&ohdoc.includes('45 days')&&!ohdoc.includes('starting point'),'Ohio security document is adoption-ready: governance sections, Ohio periods filled');
assert(fs.readFileSync('national/cannabis-compliance-documents.html','utf8').includes('ohio-cannabis-security-policy.html'),'document index lists Ohio');
assert(fs.readFileSync('national/ohio-cannabis-compliance.html','utf8').includes('ohio-cannabis-security-policy.html'),'state page links its documents');
const proc=fs.readFileSync('national/cannabis-compliance-procedures.html','utf8');
assert(proc.includes('id="st-WA"')&&proc.includes('314-55-018'),'procedures page lists each state with its rule');
assert(fs.readFileSync('national/cannabis-compliance.html','utf8').includes('cannabis-compliance-procedures.html'),'hub links the procedures page');
d.getElementById('f-business').value='Golden <b>Leaf</b> Co';d.getElementById('cb-make').click();
const out=d.getElementById('cb-out');assert(!out.hidden);
assert(out.textContent.includes('Golden <b>Leaf</b> Co'));assert(!out.querySelector('b'),'typed text is escaped');
assert(out.textContent.includes('What California requires'));assert(out.textContent.includes('Why this policy exists'));assert(out.textContent.includes('How it gets checked'));assert(!/\{[a-z_]+\}/.test(out.innerHTML),'every fill-in replaced');
assert(out.textContent.includes('__________'),'blanks print as lines');
const s=d.getElementById('cb-state');const pickState=v=>{s.value=v;s.dispatchEvent(new w.Event('change'))};
const pickType=v=>{const r=d.querySelector('input[name=type][value='+v+']');r.checked=true;r.dispatchEvent(new w.Event('change'))};
pickState('NONE');pickType('hemp-grower');
d.getElementById('cb-make').click();assert(out.textContent.includes('hemp businesses answer to the USDA'));
// Hemp guides: a state with no cannabis license offers only the hemp choices, with its own rules and periods filled in
pickState('CA');pickType('retail');assert.equal([...s.options].find(o=>o.value==='IN').textContent,'Indiana (hemp only)');
pickState('IN');assert(d.querySelector('input[name=type]:checked').value.startsWith('hemp-'),'a hemp-only state switches to a hemp business');
assert(d.querySelector('input[name=type][value=retail]').disabled);assert(d.getElementById('cb-note').textContent.includes('no state cannabis license'));
assert(d.getElementById('cb-policies').textContent.includes('Required in Indiana'));d.getElementById('cb-make').click();
assert(out.textContent.includes('What Indiana requires'));assert(!/\{[a-z_]+\}/.test(out.innerHTML),'every hemp fill-in replaced');assert(!out.textContent.includes('hemp or hemp'));
pickType('hemp-store');assert(boxes().some(b=>b.value==='hemp-product-check'));assert(!boxes().some(b=>b.value==='hemp-crop'),'a store gets no crop policy');
pickState('GA');pickType('retail');assert(!d.querySelector('input[name=type][value=retail]').disabled,'Georgia has both programs');
assert(boxes().some(b=>b.value==='sales-id'));
assert.equal(sent(),0);assert.equal(w.localStorage.length,0);
// Word files: the builder's manual, one policy page and a whole state set are real .docx packages
const {execFileSync}=require('node:child_process'),os=require('node:os'),path=require('node:path');const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'docx-'));
const docx=fs.readFileSync('assets/compliance-docx.js','utf8');w.eval(docx);
pickState('CA');pickType('retail');d.getElementById('cb-make').click();
fs.writeFileSync(path.join(tmp,'manual.docx'),Buffer.from(w.ReeferDocx.build({title:'Golden <b>Leaf</b> & Co',parts:[{el:out}],breakEach:true})));
const one=new JSDOM(ohdoc,{url:'https://example.org/ohio-cannabis-security-policy.html'}).window.document.getElementById('doc');
fs.writeFileSync(path.join(tmp,'one.docx'),Buffer.from(w.ReeferDocx.build({title:'Ohio security',parts:[{el:one}]})));
for(const guide of ['ohio-cannabis-compliance.html','indiana-hemp-compliance.html']){
  const g=new JSDOM(fs.readFileSync('national/'+guide,'utf8')).window.document,set=JSON.parse(g.getElementById('set-data').textContent);
  assert.equal(g.querySelectorAll('#set button[data-set]:not([data-print])').length,set.types.length,guide+' has a download for every business type');
  for(const x of set.docs)assert(fs.existsSync('national/'+x[1]),x[1]);
  const type=set.types[0],parts=type.docs.map(i=>({title:set.docs[i][0],el:new JSDOM(fs.readFileSync('national/'+set.docs[i][1],'utf8'),{url:'https://example.org/'}).window.document.getElementById('doc')}));
  fs.writeFileSync(path.join(tmp,'set-'+guide.slice(0,4)+'.docx'),Buffer.from(w.ReeferDocx.build({title:set.state+' set',parts,cover:{title:set.state+' set',lines:['Business: ____'],note:'n'}})));
}
process.stdout.write(execFileSync('python3',['tests/check_docx.py',...fs.readdirSync(tmp).map(f=>path.join(tmp,f))]).toString());
if(process.env.KEEP_DOCX)fs.cpSync(tmp,process.env.KEEP_DOCX,{recursive:true});fs.rmSync(tmp,{recursive:true});
({w,d,sent}=open('california-cannabis-compliance.html','compliance-letter.js'));
d.getElementById('l-town').value='Arcata';d.getElementById('l-make').click();
const t=d.getElementById('l-text').value;assert(t.includes('in California, in Arcata'));assert(t.startsWith('Dear'));
assert(d.getElementById('l-mail').href.startsWith('mailto:?subject='));assert.equal(sent(),0);
({w,d,sent}=open('kansas-hemp-compliance.html','compliance-letter.js'));d.getElementById('l-make').click();
assert(d.getElementById('l-text').value.includes('hemp rules work in real life'));assert.equal(sent(),0);
({w,d,sent}=open('ohio-anything-of-value-policy.html','aov-policy.js'));
const ao=d.getElementById('aov-out');assert(ao.textContent.includes('Anything of Value Policy and Procedure'),'policy shows on load');
assert(ao.textContent.includes('1301:18-9-07'),'policy cites the rule');assert(ao.textContent.includes('__________'),'blanks print as lines');
const co=d.getElementById('aov-company');co.value='Buckeye <i>Grow</i>';co.dispatchEvent(new w.Event('input',{bubbles:true}));
assert(ao.textContent.includes('Buckeye <i>Grow</i>'));assert(!ao.querySelector('i'),'typed text is escaped');
assert(!/\{[a-z_]+\}/.test(ao.innerHTML),'every fill-in replaced');assert(ao.textContent.includes('within 5 business days'),'defaults fill in');
assert.equal(sent(),0);assert.equal(w.localStorage.length,0);
w.eval(docx);let aovFile=null;w.ReeferDocx.save=(b,n)=>{aovFile={b,n}};d.getElementById('aov-word').click();
assert(aovFile&&aovFile.n==='Buckeye-i-Grow-i-anything-of-value-policy','the Word button makes a .docx');assert.equal(Buffer.from(aovFile.b).subarray(0,2).toString(),'PK');
if(process.env.KEEP_DOCX)fs.writeFileSync(path.join(process.env.KEEP_DOCX,'aov.docx'),Buffer.from(aovFile.b));
// The full set: one press gathers the state's policy pages from this site into one Word file, and print shows only the set
async function fullSet(){
  const {w,d}=open('kansas-hemp-compliance.html','compliance-docx.js');const asked=[];let saved=null,printed=0;
  w.fetch=f=>{asked.push(f);return Promise.resolve({ok:true,text:()=>Promise.resolve(fs.readFileSync('national/'+f,'utf8'))})};
  w.print=()=>{printed++};w.eval(fs.readFileSync('assets/compliance-set.js','utf8'));w.ReeferDocx.save=(b,n)=>{saved=[b,n]};
  const data=JSON.parse(d.getElementById('set-data').textContent),t=data.types.find(x=>x.id==='hemp-processor');
  const until=async f=>{for(let i=0;i<200&&!f();i++)await new Promise(r=>setTimeout(r,20));assert(f())};
  d.querySelector('button[data-set=hemp-processor]:not([data-print])').click();await until(()=>saved);
  assert.equal(new Set(asked).size,t.docs.length);assert(asked.every(f=>/^kansas-hemp-[a-z-]+-policy\.html$/.test(f)),'reads only this state\u2019s pages');
  assert.equal(saved[1],'kansas-hemp-hemp-processor-policies'.replace('hemp-hemp','hemp'));assert(d.getElementById('set-status').textContent.includes('downloading'));
  await until(()=>true);d.querySelector('button[data-set=hemp-processor][data-print]').click();await until(()=>printed);
  assert(d.body.classList.contains('printing-set'));assert.equal(d.querySelectorAll('#set-print .pdoc').length,t.docs.length);
  w.dispatchEvent(new w.Event('afterprint'));assert(!d.getElementById('set-print'));
  w.fetch=()=>Promise.resolve({ok:false});d.querySelector('button[data-set=hemp-grower]').click();
  await until(()=>d.getElementById('set-status').textContent.includes('did not load')||d.getElementById('set-status').textContent.includes('downloading'));
}
const hub=fs.readFileSync('national/cannabis-compliance.html','utf8');
const price=JSON.parse(fs.readFileSync('data/compliance/hub.json','utf8')).review.price;
if(!price)assert(!/id="review"[\s\S]*?\$\d/.test(hub.split('</section>').find(x=>x.includes('id="review"'))),'no price published until the owner picks one');
fullSet().then(()=>console.log('PASS: procedures page by state; compliance builder follows state and type, hemp-only states build hemp policies, Word files are valid .docx packages (one policy, a manual, whole state sets), escapes and fills, shows state rules, stays in the browser; letter builds; Ohio anything-of-value policy fills and escapes; no review price yet.'),e=>{console.error(e);process.exit(1)});
