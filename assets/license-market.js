// License marketplace (license_market.py): listing filters, the license check, and the listing form.
// The license check reads this site's own copies of the states' lists (data/license-check/<ST>.json); what is typed there
// goes nowhere. The listing form is sent only when the visitor presses send, through assets/site-forms.js.
(function () {
  'use strict';
  var doc = document, cache = {};
  function $(id) { return doc.getElementById(id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function norm(s) { return String(s || '').toLowerCase().replace(/[^a-z0-9]/g, ''); }
  function each(list, fn) { Array.prototype.forEach.call(list, fn); }
  function today() { var d = new Date(); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); }
  function longDate(s) {
    var p = String(s || '').split('-');
    return p.length === 3 ? ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][+p[1] - 1] + ' ' + (+p[2]) + ', ' + p[0] : s;
  }
  function query(k) { try { return new URLSearchParams(location.search).get(k) || ''; } catch (e) { return ''; } }
  function track(n) { if (window.directoryTrack) window.directoryTrack(n); }

  function load(code) {
    if (!cache[code]) {
      cache[code] = fetch('../data/license-check/' + code + '.json').then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (d) {
        d.items = d.rows.map(function (a) { var o = {}; d.fields.forEach(function (f, i) { o[f] = a[i]; }); o.key = norm(o.number); o.text = (o.name + ' ' + o.licensee).toLowerCase(); return o; });
        return d;
      });
      cache[code].catch(function () { delete cache[code]; });
    }
    return cache[code];
  }
  /* An exact number first; otherwise every word typed has to be in the name. */
  function search(d, q) {
    var k = norm(q), words = q.toLowerCase().split(/\s+/).filter(Boolean);
    var hit = k ? d.items.filter(function (o) { return o.key && o.key === k; }) : [];
    if (hit.length) return { how: 'number', items: hit };
    hit = words.length && k.length > 1 ? d.items.filter(function (o) { return words.every(function (w) { return o.text.indexOf(w) > -1; }) || (k.length > 4 && o.key.indexOf(k) > -1); }) : [];
    return { how: 'name', items: hit };
  }
  function status(o) { return o.active === 0 ? 'Inactive' + (o.status ? ': ' + o.status : '') : (o.status || (o.active === 1 ? 'On the current list' : 'Status not given')); }

  /* ---- listings ---- */
  function listings() {
    var list = $('lm-list'), form = $('lm-filters');
    var over = $('lm-over');
    if (over && over.getAttribute('data-until') < today()) over.hidden = false;
    if (!list || !form) return;
    each(list.querySelectorAll('.lm-item'), function (li) { if (li.getAttribute('data-until') < today()) li.parentNode.removeChild(li); });
    var items = list.querySelectorAll('.lm-item'), kind = $('lm-kind'), state = $('lm-state'), type = $('lm-type'), max = $('lm-max'), empty = $('lm-empty');
    if (query('state')) state.value = query('state').toUpperCase();
    if (query('kind')) kind.value = query('kind');
    if (!items.length) {
      if (empty) { empty.hidden = false; empty.querySelector('h3').textContent = 'No listings yet'; }
      if (state.value) $('lm-count').textContent = 'No listings in ' + state.options[state.selectedIndex].text + ' yet.';
      return;
    }
    form.hidden = false;
    function has(li, a, v) { return !v || (' ' + li.getAttribute(a) + ' ').indexOf(' ' + v + ' ') > -1; }
    function run() {
      var n = 0;
      each(items, function (li) {
        var p = +li.getAttribute('data-price');
        var ok = has(li, 'data-kind', kind.value) && has(li, 'data-states', state.value) && has(li, 'data-types', type.value) && (!max.value || (p && p <= +max.value));
        li.hidden = !ok; if (ok) n++;
      });
      $('lm-count').textContent = n + ' of ' + items.length + (items.length === 1 ? ' listing' : ' listings') + ' shown';
      if (empty) empty.hidden = n > 0;
    }
    each([kind, state, type, max], function (s) { s.addEventListener('change', run); });
    run();
  }

  /* ---- license check ---- */
  function check() {
    var form = $('lm-check'), out = $('c-out'), raw = $('lm-info');
    if (!form || !raw) return;
    var info = JSON.parse(raw.textContent), state = $('c-state'), q = $('c-q');
    function rule(s) { return s.h ? '<p><strong>Can it be sold?</strong> ' + esc(s.h) + ' <a href="' + esc(s.p) + '">' + esc(s.n) + '’s transfer rules</a></p>' : ''; }
    function regulator(s) { return s.r ? '<p>Confirm it with the <a href="' + esc(s.r) + '" target="_blank" rel="noopener">' + esc(s.rn) + '</a>.</p>' : ''; }
    function say(html, warn) { out.innerHTML = '<div class="lm-result' + (warn ? ' warn' : '') + '">' + html + '</div>'; }
    function one(o, d, s) {
      var src = d.sources[o.source], rows = [['Type', o.type], ['Status', status(o)], ['License holder', o.licensee], ['License number', o.number || 'Not on the state’s list'], ['Where', [o.city, o.county && o.county + ' County'].filter(Boolean).join(', ')],
        ['Issued', longDate(o.issued)], ['Expires', longDate(o.expires)]];
      var no = o.flags.indexOf('mn-hemp') > -1 || o.flags.indexOf('inactive') > -1;
      return '<div class="lm-result' + (no ? ' warn' : '') + '"><h3>' + esc(o.name) + '</h3><dl>' + rows.filter(function (r) { return r[1]; }).map(function (r) { return '<dt>' + r[0] + '</dt><dd>' + esc(r[1]) + '</dd>'; }).join('') + '</dl>' +
        o.flags.map(function (f) { return info.flags[f] ? '<p class="lm-flag">' + esc(info.flags[f]) + (f === 'mn-se' && o.until ? ' By the issue date on the list, that runs to <strong>' + longDate(o.until) + '</strong>.' : '') + '</p>' : ''; }).join('') +
        '<p class="muted">From <a href="' + esc(src.url) + '" target="_blank" rel="noopener">' + esc(src.title) + '</a>, copied ' + longDate(src.on) + '. A dated copy, not a live check.</p></div>';
    }
    function run() {
      var s = info.states[state.value], text = q.value.trim();
      if (!s) { say('<p>Pick a state first.</p>', true); state.focus(); return; }
      if (!s.d) { say('<h3>We can’t search ' + esc(s.n) + ' yet</h3><p>We don’t have a copy of this state’s license list, so check with the regulator.</p>' + regulator(s) + rule(s), true); return; }
      if (norm(text).length < 2) { say('<p>Type a license number, or at least two letters of the name.</p>', true); q.focus(); return; }
      out.textContent = 'Checking…'; track('license-check:' + state.value);
      load(state.value).then(function (d) {
        var r = search(d, text), n = r.items.length;
        if (!n) {
          say('<h3>No match in ' + esc(s.n) + '</h3><p>' + (s.o ? 'Our ' + esc(s.n) + ' copy only has ' + esc(s.o) + '. ' : '') + 'It isn’t on the copy we have. That can mean a typo, a newer license, or one that isn’t there. Try part of the name.</p>' + regulator(s) + rule(s), true);
          return;
        }
        out.innerHTML = '<h2>' + (n === 1 ? '1 match' : n > 10 ? 'First 10 of ' + n + ' matches' : n + ' matches') + '</h2>' + r.items.slice(0, 10).map(function (o) { return one(o, d, s); }).join('') +
          '<div class="lm-result">' + rule(s) + regulator(s) + '</div>';
      }, function () { say('<p>The list didn’t load. Try again in a minute.</p>' + regulator(s), true); });
    }
    form.addEventListener('submit', function (e) { e.preventDefault(); run(); });
    if (query('state')) state.value = query('state').toUpperCase();
    if (query('q')) { q.value = query('q'); if (state.value) run(); }
  }

  /* ---- the listing form ---- */
  function post() {
    var form = $('lm-post');
    if (!form) return;
    var say = function (t) { $('lm-status').textContent = t; }, types = form.querySelectorAll('input[name=types]'), last = '', test = query('test') === '1';
    function kind() { var k = form.querySelector('input[name=kind]:checked'); return k ? k.value : 'sale'; }
    function show() {
      var k = kind();
      each(form.querySelectorAll('[data-for]'), function (el) {
        var on = (' ' + el.getAttribute('data-for') + ' ').indexOf(' ' + k + ' ') > -1;
        el.hidden = !on;
        if (el.tagName === 'FIELDSET' || el.tagName === 'OPTION') el.disabled = !on;
        each(el.querySelectorAll('input[type=checkbox]'), function (c) { c.disabled = !on; });
      });
      /* ?test=1 checks that the form reaches the inbox. Nobody confirms anything: both boxes are off and the entry says TEST. */
      if (test) { $('p-auth').disabled = $('p-rules').disabled = true; say('Test mode. This entry is marked TEST and is never a listing.'); }
      var role = $('p-role');
      if (role.selectedOptions && role.selectedOptions[0] && role.selectedOptions[0].disabled) role.value = '';
      broker();
    }
    function broker() { $('p-broker').hidden = $('p-role').value !== 'Broker'; }
    function needType() { var any = Array.prototype.some.call(types, function (t) { return t.checked; }); types[0].setCustomValidity(any ? '' : 'Tick at least one license type.'); }
    each(form.querySelectorAll('input[name=kind]'), function (r) { r.addEventListener('change', show); });
    each(types, function (t) { t.addEventListener('change', needType); });
    $('p-role').addEventListener('change', broker);
    function hash() { var h = location.hash.slice(1), r = form.querySelector('input[name=kind][value="' + (/^[a-z]+$/.test(h) ? h : 'none') + '"]'); if (r) { r.checked = true; show(); } }
    window.addEventListener('hashchange', hash);

    /* The match shows as soon as both boxes are filled, so a seller sees a hemp or social equity lock before writing an ad. */
    var FLAG = { 'inactive': 'The state lists this license as inactive.', 'mn-hemp': 'Minnesota law says a hemp edible license can’t be transferred, so we can’t list it.',
      'mn-se': 'Marked social equity: for three years from issue it can go only to another social equity buyer.', 'mn-uncapped': 'Get Minnesota’s written answer on transferring this type before you sell.',
      'ny-caurd': 'A conditional (CAURD) license: most sales can’t go through in the first four years.', 'ny-see': 'New York lists an equity category here, which can limit who may buy.',
      'il-se': 'Marked social equity: a buyer who doesn’t qualify may owe the state money back within five years.', 'wa-se': 'A social equity license, which can’t move in year one.' };
    function match() {
      var code = $('p-state').value, n = $('p-number').value.trim(), box = $('p-match');
      last = '';
      if (!code || norm(n).length < 4 || norm(n) === 'none') { box.innerHTML = ''; return Promise.resolve(); }
      return load(code).then(function (d) {
        if ($('p-state').value !== code || $('p-number').value.trim() !== n) return;
        var r = search(d, n);
        if (r.how !== 'number') { last = 'No exact number match in our copy'; box.innerHTML = '<p class="lm-flag">We don’t see that number on our copy of the state’s list. You can still send it, and we’ll check with the regulator.</p>'; return; }
        var o = r.items[0], src = d.sources[o.source];
        last = o.name + ' | ' + o.type + ' | ' + status(o) + ' | list copied ' + src.on + (o.flags.length ? ' | flags: ' + o.flags.join(', ') + (o.until ? ' until ' + o.until : '') : '');
        box.innerHTML = '<p class="lm-flag"><strong>Found it:</strong> ' + esc(o.name) + ', ' + esc(o.type) + (o.city ? ', ' + esc(o.city) : '') + '. ' + o.flags.map(function (f) { return esc(FLAG[f] || ''); }).join(' ') + '</p>';
        if (!$('p-business').value) $('p-business').value = o.licensee || o.name;
      }, function () { last = 'Our copy has no list for this state'; box.innerHTML = '<p class="lm-flag">We check this state by hand with the regulator.</p>'; });
    }
    $('p-state').addEventListener('change', match); $('p-number').addEventListener('change', match);

    function answers() {
      var out = [], groups = {};
      each(form.elements, function (el) {
        if (el.disabled || !el.name || (el.closest && el.closest('fieldset:disabled,[hidden]'))) return;
        var label = el.getAttribute('data-label') || el.name;
        if (el.name === 'types' || el.name === 'includes') { if (el.checked) { if (!groups[el.name]) { groups[el.name] = []; out.push([el.name === 'types' ? 'License types' : 'Comes with', groups[el.name]]); } groups[el.name].push(el.value); } return; }
        if (el.type === 'radio') { if (el.checked) out.push(['Listing', label]); return; }
        if (el.type === 'checkbox') { out.push([label, el.checked ? 'Yes' : 'No']); return; }
        var v = el.tagName === 'SELECT' && el.value ? el.options[el.selectedIndex].text : el.value;
        if (String(v).trim()) out.push([label, String(v).trim()]);
      });
      if (last && kind() !== 'wanted') out.push(['State list match', last]);
      return out.map(function (p) { return [p[0], Array.isArray(p[1]) ? p[1].join(', ') : p[1]]; });
    }
    form.addEventListener('submit', function (e) {
      e.preventDefault(); needType();
      if (!form.reportValidity()) { say('Some answers are missing. The first one is marked.'); return; }
      var btn = form.querySelector('[type=submit]'); btn.disabled = true; say('Checking the license, then sending…');
      match().then(function () {
        var f = answers(), k = kind(), st = $('p-state');
        if (test) f.unshift(['TEST ENTRY', 'Not a listing. Delete it.']);
        var o = { type: (test ? 'TEST ' : '') + 'License marketplace: ' + k, fields: f, name: $('p-name').value, email: $('p-email').value, phone: $('p-phone').value,
          organization: k === 'wanted' ? '' : $('p-business').value, place: k === 'wanted' ? $('w-states').value : st.value ? st.options[st.selectedIndex].text : '', details: $('p-headline').value + '\n\n' + $('p-body').value };
        return window.SiteForms.send(o).then(function () {
          form.reset(); $('p-match').innerHTML = ''; last = ''; show(); track('license-post:' + k);
          say('Thank you, we have it. Nothing is public yet. We’ll check the license, contact the holder, and send you the page to approve.');
        }, function () {
          location.href = 'mailto:' + form.querySelector('[data-mail]').getAttribute('data-mail') + '?subject=' + encodeURIComponent('License marketplace: ' + k) + '&body=' + encodeURIComponent(f.map(function (p) { return p[0] + ': ' + p[1]; }).join('\n'));
          say('That didn’t go through, so your email app is opening with your answers filled in. Press send there.');
        });
      }).then(function () { btn.disabled = false; $('lm-status').scrollIntoView({ block: 'nearest' }); });
    });
    show(); hash();
  }

  function start() { listings(); check(); post(); }
  if (doc.readyState === 'loading') doc.addEventListener('DOMContentLoaded', start); else start();
}());
