// State license finder (licensee_pages.py): filters the state's licenses in the page and shows them in a table and on
// the map. The list comes from this site (data/licensee-finder/<ST>.json); nothing is sent anywhere. Without
// JavaScript the county and city pages list the same licenses.
(function () {
  'use strict';
  var PAGE = 200;
  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function start() {
    var src = $('lic-src'), root = $('lic-finder');
    if (!src || !root || !window.fetch) return;
    var form = root.querySelector('form'), table = $('f-table'), body = table.tBodies[0], more = $('f-more'), count = $('f-count');
    var q = $('f-q'), cat = $('f-cat'), type = $('f-type'), status = $('f-status'), place = $('f-place'), mapRoot = $('f-map');
    count.textContent = 'Loading the list…';
    fetch(src.href).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }).then(function (data) {
      var F = {}; data.fields.forEach(function (f, i) { F[f] = i; });
      var cats = data.categories || {};
      var rows = data.rows.map(function (a) {
        var o = {}; data.fields.forEach(function (f, i) { o[f] = a[i]; });
        o.kinds = ' ' + [o.category].concat(o.also || []).join(' ') + ' ';
        o.text = [o.name, o.licensee, o.city, o.street, o.zip, o.county, o.license_number, o.license_type].join(' ').toLowerCase();
        return o;
      });
      var pm = null;
      if (mapRoot && window.PlaceMap && window.PlaceMap.ok()) {
        try { pm = window.PlaceMap.create(mapRoot, { unit: 'mi', noun: ['license', 'licenses'] }); } catch (e) { mapRoot.hidden = true; }
      }
      var hits = [], shown = 0, zip3 = '', wider = $('f-wider');
      if (!count.hasAttribute('tabindex')) count.setAttribute('tabindex', '-1');
      if (!wider) { wider = document.createElement('div'); wider.id = 'f-wider'; wider.hidden = true; count.parentNode.insertBefore(wider, count.nextSibling); }
      function addr(o) {
        var tail = [o.zip].filter(Boolean).join(' ');
        return [o.street, o.city, tail].filter(Boolean).join(', ') || (o.county ? o.county + ' County' : '');
      }
      function stat(o) {
        if (o.active === 0) return 'Inactive' + (o.status ? ': ' + o.status : '');
        return o.status || (o.active === 1 ? 'Active' : 'Status not given');
      }
      function row(o) {
        var links = [];
        if (o.phone) links.push('<a href="tel:' + esc(o.phone.replace(/[^0-9+]/g, '')) + '">' + esc(o.phone) + '</a>');
        if (o.website) links.push('<a href="' + esc(o.website) + '" target="_blank" rel="noopener nofollow">' + esc(o.website.replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, '').slice(0, 40)) + '</a>');
        var name = esc(o.name);
        if (o.store) name = '<a href="' + esc(o.store) + '">' + name + '</a>';
        else if (o.page) name = '<a href="' + esc(o.page) + '#' + esc(o.id) + '">' + name + '</a>';
        var legal = o.licensee && o.licensee !== o.name ? '<span class="sub">' + esc(o.licensee) + '</span>' : '';
        return '<tr' + (o.active === 0 ? ' class="lic-off"' : '') + '><th scope="row">' + name + legal + '</th><td>' + esc(o.license_type || cats[o.category] || '') +
          '</td><td><span class="st">' + esc(stat(o)) + '</span></td><td>' + esc(addr(o)) + '</td><td>' + esc(o.license_number || '') +
          '</td><td>' + links.join('<br>') + '</td></tr>';
      }
      function render(reset) {
        if (reset) { body.innerHTML = ''; shown = 0; }
        var next = hits.slice(shown, shown + PAGE);
        body.insertAdjacentHTML('beforeend', next.map(row).join(''));
        shown += next.length;
        table.hidden = hits.length === 0;
        more.hidden = shown >= hits.length;
        more.textContent = 'Show ' + Math.min(PAGE, hits.length - shown) + ' more (' + shown.toLocaleString() + ' of ' + hits.length.toLocaleString() + ' shown)';
      }
      // Every word must appear somewhere in the record, in any order ("21220 baltimore", "main st columbus").
      function words(text) { return text.trim().toLowerCase().split(/\s+/).filter(Boolean); }
      function matches(o, f) {
        return f.w.every(function (x) { return o.text.indexOf(x) > -1; }) && (!f.zip3 || (o.zip || '').slice(0, 3) === f.zip3) &&
          (!f.k || o.kinds.indexOf(' ' + f.k + ' ') > -1) && (!f.t || o.license_type === f.t) &&
          (!f.s || (f.s === 'on' ? o.active !== 0 : o.active === 0)) && (!f.p || o.page === f.p);
      }
      function current() {
        return { w: words(q.value), zip3: zip3, k: cat.value, t: type.value, s: status.value, p: place.value };
      }
      function howMany(f) { var n = 0; rows.forEach(function (o) { if (matches(o, f)) n++; }); return n; }
      function copy(f, change) { var c = {}; for (var x in f) c[x] = f[x]; for (var y in change) c[y] = change[y]; return c; }
      // No match: offer the wider searches that would find something, each with its count, so a phone user is not left
      // with an empty screen. A ZIP code with no license offers the ZIP codes around it (same first three digits).
      function offerWider(f) {
        var opts = [], zipWord = f.w.filter(function (x) { return /^\d{5}$/.test(x); })[0];
        if (zipWord) {
          var near = copy(f, { w: f.w.filter(function (x) { return x !== zipWord; }), zip3: zipWord.slice(0, 3) });
          opts.push(['zip', 'ZIP codes near ' + zipWord + ' (starting ' + zipWord.slice(0, 3) + ')', near]);
        }
        if (f.p) opts.push(['place', 'Anywhere in the state', copy(f, { p: '' })]);
        if (f.k || f.t) opts.push(['kind', 'Every kind of business and license type', copy(f, { k: '', t: '' })]);
        if (f.s) opts.push(['status', 'Inactive licenses too', copy(f, { s: '' })]);
        if (opts.length > 1) opts.push(['all', 'All of these', copy(f, { p: '', k: '', t: '', s: '', zip3: zipWord ? zipWord.slice(0, 3) : f.zip3,
          w: zipWord ? f.w.filter(function (x) { return x !== zipWord; }) : f.w })]);
        var html = [];
        opts.forEach(function (o) {
          var n = howMany(o[2]);
          if (n) html.push('<li><button type="button" class="lic-more" data-wider="' + o[0] + '">' + esc(o[1]) + ' (' + n.toLocaleString() + ')</button></li>');
        });
        wider.innerHTML = html.length ? '<p>No license matches all of that. Try a wider search:</p><ul>' + html.join('') + '</ul>'
          : '<p>No license matches. Check the spelling, try fewer words, or pick a county or city from the list below.</p>';
        wider.hidden = false;
        wider._opts = opts;
      }
      function apply(f) {
        q.value = f.w.join(' '); zip3 = f.zip3 || ''; cat.value = f.k; type.value = f.t; status.value = f.s; place.value = f.p;
        run();
        count.focus();
      }
      wider.addEventListener('click', function (e) {
        var b = e.target.closest && e.target.closest('button[data-wider]');
        if (!b) return;
        var o = (wider._opts || []).filter(function (x) { return x[0] === b.getAttribute('data-wider'); })[0];
        if (o) apply(o[2]);
      });
      function run() {
        var f = current();
        hits = rows.filter(function (o) { return matches(o, f); });
        var pins = hits.filter(function (o) { return typeof o.lat === 'number'; });
        count.textContent = (f.zip3 ? 'ZIP codes starting ' + f.zip3 + ': ' : '') + hits.length.toLocaleString() + ' of ' +
          rows.length.toLocaleString() + ' licenses match; ' + pins.length.toLocaleString() + ' on the map' +
          (hits.length > PAGE ? '. The list shows them ' + PAGE + ' at a time.' : '.');
        if (hits.length) { wider.hidden = true; wider.innerHTML = ''; } else offerWider(f);
        render(true);
        if (pm) pm.set(pins.map(function (o) {
          return { id: o.id, lat: o.lat, lon: o.lon, name: o.name, sub: addr(o) + ' · ' + stat(o),
            dir: 'https://www.google.com/maps/dir/?api=1&destination=' + o.lat + ',' + o.lon,
            more: o.store || (o.page ? o.page + '#' + o.id : ''), moreLabel: o.store ? 'See its store page' : 'See it on its county page' };
        }), { fit: true });
      }
      var wait;
      q.addEventListener('input', function () { zip3 = ''; clearTimeout(wait); wait = setTimeout(run, 200); });
      [cat, type, status, place].forEach(function (el) { el.addEventListener('change', run); });
      more.addEventListener('click', function () { render(false); });
      form.hidden = false;
      run();
    }).catch(function () {
      count.textContent = 'The list did not load. Every license is also on the county and city pages below.';
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
