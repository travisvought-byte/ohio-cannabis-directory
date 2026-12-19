// State license finder (December 19, 2026): every search word must match in any order, a ZIP code or city finds its
// licenses, long results page 200 at a time, and a search with no match offers the wider searches that would find
// something (ZIP codes nearby, the whole state, every kind, inactive too) instead of an empty screen.
const assert = require('node:assert/strict'), fs = require('node:fs'), { JSDOM } = require('jsdom');
const read = f => fs.readFileSync(f, 'utf8');

async function finder(page, code) {
  const data = JSON.parse(read(`data/licensee-finder/${code}.json`));
  const html = read(`national/${page}`).replace(/<script[\s\S]*?<\/script>/g, '');
  const dom = new JSDOM(html, { runScripts: 'outside-only', url: `https://the-reefer.com/national/${page}` });
  const w = dom.window;
  w.fetch = () => Promise.resolve({ ok: true, json: () => Promise.resolve(data) });
  w.eval(read('assets/licensee-finder.js'));
  await new Promise(r => setTimeout(r, 30));
  const $ = id => w.document.getElementById(id);
  const type = async (text) => { $('f-q').value = text; $('f-q').dispatchEvent(new w.Event('input')); await new Promise(r => setTimeout(r, 260)); };
  const rows = () => $('f-table').tBodies[0].rows.length;
  return { w, $, type, rows, data };
}

(async () => {
  // Maryland: a city and a ZIP, in either order
  const md = await finder('maryland-cannabis-licenses.html', 'MD');
  const F = {}; md.data.fields.forEach((f, i) => { F[f] = i; });
  const withZip = md.data.rows.find(r => r[F.zip] && r[F.city]);
  const zip = withZip[F.zip], city = String(withZip[F.city]).split(' ')[0];
  await md.type(`${zip} ${city}`);
  assert(md.rows() > 0 && /licenses match/.test(md.$('f-count').textContent), 'ZIP then city finds licenses');
  const a = md.rows();
  await md.type(`${city} ${zip}`);
  assert.equal(md.rows(), a, 'word order does not matter');
  assert(md.$('f-wider').hidden, 'no wider-search offer when something matches');

  // a ZIP with no license offers the ZIP codes around it, and pressing it shows them
  const prefix = zip.slice(0, 3);
  const used = new Set(md.data.rows.map(r => r[F.zip]).filter(Boolean));
  let empty = null;
  for (let i = 0; i < 100 && !empty; i++) { const z = prefix + String(i).padStart(2, '0'); if (!used.has(z)) empty = z; }
  assert(empty, 'found an unused ZIP in the same area');
  await md.type(empty);
  assert.equal(md.rows(), 0);
  const wider = md.$('f-wider');
  assert(!wider.hidden && /Try a wider search/.test(wider.textContent), 'empty result offers a wider search');
  const zipBtn = wider.querySelector('button[data-wider="zip"]');
  assert(zipBtn && new RegExp(`starting ${prefix}`).test(zipBtn.textContent), 'offers nearby ZIP codes with a count');
  zipBtn.click();
  assert(md.rows() > 0 && md.$('f-count').textContent.startsWith(`ZIP codes starting ${prefix}`), 'nearby ZIP codes shown');
  assert(md.w.document.activeElement === md.$('f-count'), 'focus moves to the result count');

  // a filter that hides everything offers to drop it
  await md.type(city);
  md.$('f-status').value = 'off'; md.$('f-status').dispatchEvent(new md.w.Event('change'));
  if (md.rows() === 0) {
    const s = md.$('f-wider').querySelector('button[data-wider="status"]');
    assert(s, 'offers inactive licenses too');
    s.click();
    assert(md.rows() > 0 && md.$('f-status').value === '', 'status filter widened');
  }

  // nonsense still says what to do next
  await md.type('zzqqxx-no-such-license');
  assert(/Check the spelling/.test(md.$('f-wider').textContent), 'no wider search possible: says what to try');

  // Washington: a long list pages 200 at a time and says how many are shown
  const wa = await finder('washington-cannabis-licenses.html', 'WA');
  wa.$('f-status').value = ''; wa.$('f-status').dispatchEvent(new wa.w.Event('change'));
  assert.equal(wa.rows(), 200, 'first 200');
  const more = wa.$('f-more');
  assert(!more.hidden && /\(200 of [\d,]+ shown\)/.test(more.textContent), 'Show more says how many are shown');
  more.click();
  assert(wa.rows() > 200, 'Show more adds the next page');

  // every state page carries the wider-search box and phone styles
  for (const f of fs.readdirSync('national').filter(f => /^[a-z-]+-cannabis-licenses\.html$/.test(f) && !/county|parish|borough|-city-/.test(f))) {
    const t = read(`national/${f}`);
    if (!/id="lic-finder"/.test(t)) continue;
    assert(/<div id="f-wider" hidden><\/div>/.test(t) && /@media\(max-width:640px\)\{\.lic-table/.test(t), f + ' wider-search box and phone cards');
  }
  console.log('licensee finder: ok');
})().catch(e => { console.error(e); process.exit(1); });
