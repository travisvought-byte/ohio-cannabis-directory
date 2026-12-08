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
      var hits = [], shown = 0;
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
        if (o.page) name = '<a href="' + esc(o.page) + '#' + esc(o.id) + '">' + name + '</a>';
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
        more.textContent = 'Show ' + Math.min(PAGE, hits.length - shown) + ' more';
      }
      function run() {
        var w = q.value.trim().toLowerCase(), k = cat.value, t = type.value, s = status.value, p = place.value;
        hits = rows.filter(function (o) {
          return (!w || o.text.indexOf(w) > -1) && (!k || o.kinds.indexOf(' ' + k + ' ') > -1) && (!t || o.license_type === t) &&
            (!s || (s === 'on' ? o.active !== 0 : o.active === 0)) && (!p || o.page === p);
        });
        var pins = hits.filter(function (o) { return typeof o.lat === 'number'; });
        count.textContent = hits.length.toLocaleString() + ' of ' + rows.length.toLocaleString() + ' licenses match; ' +
          pins.length.toLocaleString() + ' on the map' + (hits.length > PAGE ? '. The table shows them ' + PAGE + ' at a time.' : '.');
        render(true);
        if (pm) pm.set(pins.map(function (o) {
          return { id: o.id, lat: o.lat, lon: o.lon, name: o.name, sub: addr(o) + ' · ' + stat(o),
            dir: 'https://www.google.com/maps/dir/?api=1&destination=' + o.lat + ',' + o.lon,
            more: o.page ? o.page + '#' + o.id : '', moreLabel: 'See it on its county page' };
        }), { fit: true });
      }
      var wait;
      q.addEventListener('input', function () { clearTimeout(wait); wait = setTimeout(run, 200); });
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
