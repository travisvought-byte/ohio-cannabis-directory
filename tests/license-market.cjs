// License marketplace (December 22, 2026): the license check finds a license by number or name and shows the rule that
// touches it, the listing form shows only the questions for the listing picked and sends every answer,
// and the filters and end dates work.
const assert = require('node:assert/strict'), fs = require('node:fs'), { JSDOM } = require('jsdom');
const read = f => fs.readFileSync(f, 'utf8'), wait = ms => new Promise(r => setTimeout(r, ms));
async function open(page, { search = '', html } = {}) {
  const text = (html || read(`national/${page}`)).replace(/<script(?! type="application\/json")[\s\S]*?<\/script>/g, '');
  const dom = new JSDOM(text, { runScripts: 'outside-only', url: `https://the-reefer.com/national/${page}${search}` });
  const w = dom.window;
  w.fetch = u => { const f = String(u).replace('../', ''); return fs.existsSync(f) ? Promise.resolve({ ok: true, json: async () => JSON.parse(read(f)) }) : Promise.resolve({ ok: false, status: 404 }); };
  w.HTMLElement.prototype.scrollIntoView = () => {};
  w.sent = []; w.SiteForms = { send: o => { w.sent.push(o); return Promise.resolve('id'); } };
  w.eval(read('assets/license-market.js'));
  const $ = id => w.document.getElementById(id);
  const set = (id, v) => { $(id).value = v; $(id).dispatchEvent(new w.Event('change', { bubbles: true })); };
  await wait(20);
  return { w, $, set, d: w.document };
}
const submit = (w, f) => f.dispatchEvent(new w.Event('submit', { cancelable: true, bubbles: true }));
(async () => {
  const mn = JSON.parse(read('data/license-check/MN.json')), F = {}; mn.fields.forEach((f, i) => { F[f] = i; });
  const se = mn.rows.find(r => r[F.flags].includes('mn-se')), hemp = mn.rows.find(r => r[F.flags].includes('mn-hemp'));

  let p = await open('cannabis-license-check.html');
  const ask = async (st, q) => { p.set('c-state', st); p.$('c-q').value = q; submit(p.w, p.$('lm-check')); await wait(60); return p.$('c-out').textContent; };
  let t = await ask('MN', se[F.number].toLowerCase().replace(/-/g, ' '));
  assert(t.includes(se[F.name]) && /1 match/.test(t) && /three years/.test(t) && /runs to/.test(t), 'number found whatever its dashes, with the lock date');
  t = await ask('MN', hemp[F.number]);
  assert(/may not be transferred/.test(t) && p.d.querySelector('.lm-result.warn'), 'hemp edible license says it can’t move');
  t = await ask('MN', 'zzqqxx');
  assert(/No match in Minnesota/.test(t) && /Office of Cannabis Management/.test(t), 'no match points to the regulator');
  t = await ask('MI', 'anything');
  assert(/can’t search Michigan yet/.test(t), 'a state without a list says so');
  const oh = JSON.parse(read('data/license-check/OH.json'));
  t = await ask('OH', oh.rows[0][0]);
  assert(t.includes(oh.rows[0][1]) && /Division of Cannabis Control/.test(t), 'Ohio dispensary found');
  p = await open('cannabis-license-check.html', { search: '?state=mn&q=' + encodeURIComponent(se[F.number]) }); await wait(60);
  assert(p.$('c-out').textContent.includes(se[F.name]), 'a link can open a check');

  p = await open('post-cannabis-license.html');
  const shown = id => !p.$(id).closest('[hidden]');
  assert(shown('p-number') && !shown('w-states'), 'selling asks about the license');
  const pick = k => { const r = p.d.querySelector(`input[name=kind][value=${k}]`); r.checked = true; r.dispatchEvent(new p.w.Event('change')); };
  pick('wanted');
  assert(!shown('p-number') && shown('w-states') && p.$('p-number').closest('fieldset').disabled && p.$('p-auth').disabled, 'buying asks where, and drops the seller’s questions');
  pick('sale');
  submit(p.w, p.$('lm-post')); await wait(20);
  assert.equal(p.w.sent.length, 0, 'an empty form is not sent');
  p.set('p-state', 'MN'); p.set('p-number', se[F.number]); await wait(60);
  assert(p.$('p-match').textContent.includes(se[F.name]) && p.$('p-business').value, 'the match shows while filling it in');
  p.$('p-private').checked = true; p.d.querySelector('input[name=types]').checked = true;
  p.set('p-stage', 'unbuilt'); p.set('p-se', 'Yes'); p.$('p-headline').value = 'H'; p.$('p-body').value = 'B';
  p.set('p-role', 'License holder or owner'); p.$('p-name').value = 'N'; p.$('p-email').value = 'n@example.com'; p.$('p-public').value = 'sales@example.com';
  p.$('p-auth').checked = p.$('p-rules').checked = true;
  submit(p.w, p.$('lm-post')); await wait(80);
  assert.equal(p.w.sent.length, 1, 'a full form is sent');
  const got = Object.fromEntries(p.w.sent[0].fields);
  assert.equal(p.w.sent[0].type, 'License marketplace: sale');
  assert(got['State list match'].includes(se[F.type]) && got['State list match'].includes('mn-se until') && got['Keep name and number private'] === 'Yes' && got['License number'] === se[F.number] && !('State or states' in got), 'every answer goes, with the match');
  assert(/Nothing is public yet/.test(p.$('lm-status').textContent) && p.$('p-headline').value === '', 'says what happens next and clears');
  p.set('p-role', 'Broker'); assert(!p.$('p-broker').hidden, 'a broker is asked for a license');

  p = await open('post-cannabis-license.html', { search: '?test=1' });
  p.d.querySelector('input[name=kind][value=wanted]').checked = true; p.d.querySelector('input[name=kind][value=wanted]').dispatchEvent(new p.w.Event('change'));
  assert(p.$('p-auth').disabled && p.$('p-rules').disabled, 'a test entry confirms nothing');
  p.$('w-states').value = 'Ohio'; p.d.querySelector('input[name=types]').checked = true; p.$('p-headline').value = 'TEST'; p.$('p-body').value = 'TEST';
  p.set('p-role', p.$('p-role').querySelector('option:not([disabled]):not([value=""])').value); p.$('p-name').value = 'TEST'; p.$('p-email').value = 'n@example.com'; p.$('p-public').value = 'n@example.com';
  submit(p.w, p.$('lm-post')); await wait(80);
  assert(p.w.sent.length === 1 && /^TEST /.test(p.w.sent[0].type) && p.w.sent[0].fields[0][0] === 'TEST ENTRY' && !p.w.sent[0].fields.some(x => /ground rules|Authority/.test(x[0])), 'and says TEST');

  p = await open('cannabis-licenses-for-sale.html', { search: '?state=OH' });
  const live = JSON.parse(read('data/license-market.json')).listings.filter(x => x.status === 'live').length;
  if (!live) assert(!p.$('lm-empty').hidden && p.$('lm-filters').hidden && /No listings in Ohio yet/.test(p.$('lm-count').textContent), 'honest empty state');
  const item = (id, kind, st, price, until) => `<li class="lm-item" id="${id}" data-kind="${kind}" data-states="${st}" data-types="micro" data-until="${until}" data-price="${price}"></li>`;
  const html = read('national/cannabis-licenses-for-sale.html').replace(/<ul class="lm-list" id="lm-list">[\s\S]*?<\/ul>/, `<ul class="lm-list" id="lm-list">${item('a', 'sale', 'MN', 25000, '2999-01-01')}${item('b', 'wanted', 'MN OH', 90000, '2999-01-01')}${item('c', 'sale', 'MN', 1, '2020-01-01')}</ul>`);
  p = await open('cannabis-licenses-for-sale.html', { html });
  assert(!p.$('c') && /2 of 2/.test(p.$('lm-count').textContent), 'a listing past its date is gone');
  p.set('lm-state', 'OH'); assert(p.$('a').hidden && !p.$('b').hidden);
  p.set('lm-max', '50000'); assert(!p.$('lm-empty').hidden, 'nothing under that price in Ohio');
  console.log('license marketplace: check, form and filters pass');
})().catch(e => { console.error(e); process.exit(1); });
