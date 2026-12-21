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
const s=d.getElementById('cb-state');s.value='NONE';s.dispatchEvent(new w.Event('change'));
d.querySelector('input[name=type][value=hemp]').checked=true;d.querySelector('input[name=type][value=hemp]').dispatchEvent(new w.Event('change'));
d.getElementById('cb-make').click();assert(out.textContent.includes('hemp businesses answer to the USDA'));
assert.equal(sent(),0);assert.equal(w.localStorage.length,0);
({w,d,sent}=open('california-cannabis-compliance.html','compliance-letter.js'));
d.getElementById('l-town').value='Arcata';d.getElementById('l-make').click();
const t=d.getElementById('l-text').value;assert(t.includes('in California, in Arcata'));assert(t.startsWith('Dear'));
assert(d.getElementById('l-mail').href.startsWith('mailto:?subject='));assert.equal(sent(),0);
({w,d,sent}=open('ohio-anything-of-value-policy.html','aov-policy.js'));
const ao=d.getElementById('aov-out');assert(ao.textContent.includes('Anything of Value Policy and Procedure'),'policy shows on load');
assert(ao.textContent.includes('1301:18-9-07'),'policy cites the rule');assert(ao.textContent.includes('__________'),'blanks print as lines');
const co=d.getElementById('aov-company');co.value='Buckeye <i>Grow</i>';co.dispatchEvent(new w.Event('input',{bubbles:true}));
assert(ao.textContent.includes('Buckeye <i>Grow</i>'));assert(!ao.querySelector('i'),'typed text is escaped');
assert(!/\{[a-z_]+\}/.test(ao.innerHTML),'every fill-in replaced');assert(ao.textContent.includes('within 5 business days'),'defaults fill in');
assert.equal(sent(),0);assert.equal(w.localStorage.length,0);
const hub=fs.readFileSync('national/cannabis-compliance.html','utf8');
const price=JSON.parse(fs.readFileSync('data/compliance/hub.json','utf8')).review.price;
if(!price)assert(!/id="review"[\s\S]*?\$\d/.test(hub.split('</section>').find(x=>x.includes('id="review"'))),'no price published until the owner picks one');
console.log('PASS: procedures page by state; compliance builder follows state and type, escapes and fills, shows state rules, stays in the browser; letter builds; Ohio anything-of-value policy fills and escapes; no review price yet.');
