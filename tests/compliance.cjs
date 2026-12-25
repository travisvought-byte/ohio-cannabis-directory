// The compliance page's policy builder: drafts fill in the visitor's details, follow the license type, escape what is
// typed, and send nothing anywhere (no fetch, no storage).
const assert=require('node:assert/strict'),fs=require('node:fs');const {JSDOM}=require('jsdom');
const dom=new JSDOM(fs.readFileSync('compliance.html','utf8'),{runScripts:'dangerously',url:'https://example.org/compliance.html'});
const w=dom.window,d=w.document;let sent=0;w.fetch=()=>{sent++;return Promise.resolve()};w.navigator.sendBeacon=()=>{sent++;return true};
const set=(id,v)=>{const e=d.getElementById(id);e.value=v;e.dispatchEvent(new w.Event('change'));};
const box=id=>d.getElementById('b-pol-'+id);
set('b-type','dispensary');assert(box('dispensary').checked);assert(!box('transport').checked);assert(!box('transport').disabled);assert(box('anything-of-value').checked);
set('b-type','lab');assert(box('dispensary').disabled);assert(box('inventory').disabled);assert(box('recall').checked);
set('b-type','vendor');assert(box('bank').checked);assert(box('security').disabled);assert(!box('anything-of-value').disabled);assert(!box('anything-of-value').checked);
set('b-type','cultivator');set('b-company','Buckeye <b>Grow</b> LLC');set('b-officer','Pat Doe, Compliance Officer');set('b-logdays','7');
['operations','security','inventory','recall','training','records','packaging','advertising','bank'].forEach(id=>box(id).checked=false);
d.getElementById('builder-form').dispatchEvent(new w.Event('submit',{cancelable:true}));
const out=d.getElementById('builder-output');assert(!out.hidden);
assert.equal(out.querySelectorAll('.policy-doc').length,1);
assert(out.textContent.includes('Buckeye <b>Grow</b> LLC'));assert(!out.querySelector('b'));
assert(out.textContent.includes('within 7')||out.textContent.includes('7 business days')||out.textContent.includes('7 days'),'log days filled in');
assert(!/\{(company|officer|log_days|train_days|approver|report_to|alternate)\}/.test(out.innerHTML),'every placeholder filled');
box('operations').checked=true;d.getElementById('builder-form').dispatchEvent(new w.Event('submit',{cancelable:true}));
assert.equal(out.querySelectorAll('.policy-doc').length,2);assert(out.textContent.includes('OAC 1301:18-5-03'));
assert.match(d.getElementById('builder-status').textContent,/2 drafts are ready/);
assert.equal(sent,0);assert.equal(w.localStorage.length,0);
assert(d.querySelector('#tailored').textContent.includes('$100'));assert(d.querySelector('#tailored').textContent.includes('$1,500'));
// Download for Word gives a real .docx with both policies in it
const {execFileSync}=require('node:child_process'),os=require('node:os'),path=require('node:path');
let saved=null;w.ReeferDocx.save=(bytes,name)=>{saved={bytes,name}};d.getElementById('b-download').click();
assert(saved,'the Word button makes a file: '+d.getElementById('builder-status').textContent);assert.equal(saved.name,'Buckeye-b-Grow-b-LLC-policies');
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'ohdocx-')),f=path.join(tmp,'p.docx');fs.writeFileSync(f,Buffer.from(saved.bytes));
const text=execFileSync('python3',['-c','import sys,zipfile,re;x=zipfile.ZipFile(sys.argv[1]).read("word/document.xml").decode();print(x.count("Heading1"),re.sub("<[^>]+>"," ",x))',f],{maxBuffer:1<<26}).toString();
assert(parseInt(text)>=2);assert(text.includes('1301:18-5-03'));assert(text.includes('Buckeye &lt;b&gt;Grow'));fs.rmSync(tmp,{recursive:true});assert.equal(sent,0);
console.log('PASS: policy builder follows license type, fills and escapes details, drafts stay in the browser; tailored prices shown.');
