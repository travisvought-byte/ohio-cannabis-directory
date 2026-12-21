// Cannabis policy and procedure builder (cannabis-compliance-templates.html on the-reefer.com).
// Everything happens in this browser: nothing typed here is sent or saved.
// The data (templates, each state's written-policy rules) is written into the page by compliance_hub.py.
(function () {
  var dataEl = document.getElementById('cb-data');
  if (!dataEl) return;
  var D = JSON.parse(dataEl.textContent);
  var $ = function (id) { return document.getElementById(id); };
  var stateSel = $('cb-state'), polBox = $('cb-policies'), out = $('cb-out'), status = $('cb-status'), tools = $('cb-tools');
  var CAT = {cultivation: 'growers', manufacturing: 'manufacturers', distribution: 'distributors', retail: 'retailers', delivery: 'delivery',
    testing: 'labs', microbusiness: 'microbusinesses', all: 'every license', hemp: 'hemp'};
  var esc = function (s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); };
  var BLANK = '__________';

  function typeObj() {
    var r = document.querySelector('input[name=type]:checked');
    var id = r ? r.value : D.types[0].id;
    for (var i = 0; i < D.types.length; i++) if (D.types[i].id === id) return D.types[i];
    return D.types[0];
  }
  function size() { var r = document.querySelector('input[name=size]:checked'); return r ? r.value : 'small'; }
  function stateObj() { return D.states[stateSel.value] || null; }

  // A state rule matches the business when it names the business's category or every license.
  // A microbusiness may do several activities, so every rule for the written policy applies.
  function rulesFor(st, policyId, cat) {
    if (!st) return [];
    return st.policies.filter(function (p) {
      if (p.policy !== policyId) return false;
      if (cat === 'microbusiness' || !p.applies_to.length) return true;
      return p.applies_to.indexOf(cat) >= 0 || p.applies_to.indexOf('all') >= 0;
    });
  }

  function drawPolicies() {
    var t = typeObj(), st = stateObj(), cat = t.category;
    var core = ['security', 'inventory', 'employee-training', 'emergency', 'record-retention'];
    var html = '';
    D.templates.forEach(function (p) {
      if (p.applies_to.indexOf(cat) < 0) return;
      var rules = rulesFor(st, p.id, cat);
      var req = rules.some(function (r) { return r.required === 'required'; });
      var tag = rules.length ? '<span class="tag' + (req ? '' : ' exp') + '">' + (req ? 'Required' : 'Expected') + ' in ' + esc(st.name) + '</span>' : '';
      var on = rules.length > 0 || core.indexOf(p.id) >= 0 || (cat === 'hemp');
      html += '<label><input type="checkbox" name="pol" value="' + p.id + '"' + (on ? ' checked' : '') + '> <span><strong>' + esc(p.name) + '</strong>' + tag +
        '<br><span class="muted">' + esc(p.summary) + '</span></span></label>';
    });
    polBox.innerHTML = html || '<p>No templates for this kind of business yet.</p>';
  }

  function values() {
    var st = stateObj(), t = typeObj(), v = {};
    document.querySelectorAll('[data-fill]').forEach(function (el) { v[el.getAttribute('data-fill')] = esc(el.value.trim()); });
    v.state_name = st ? esc(st.name) : 'your state';
    v.regulator = st ? esc(st.regulator) : (t.category === 'hemp' ? 'the USDA or your state hemp program' : 'your state regulator');
    v.track_system = st && st.track ? esc(st.track) : 'the state track-and-trace system';
    Object.keys(v).forEach(function (k) { if (!v[k]) v[k] = BLANK; });
    return v;
  }
  function fill(s, v) { return esc(s).replace(/\{(\w+)\}/g, function (m, k) { return v[k] !== undefined ? v[k] : m; }); }

  function blocks(list, v) {
    return list.map(function (b) {
      if (b.p) return '<p>' + fill(b.p, v) + '</p>';
      if (b.ul || b.ol) {
        var tag = b.ul ? 'ul' : 'ol';
        return '<' + tag + '>' + (b.ul || b.ol).map(function (i) { return '<li>' + fill(i, v) + '</li>'; }).join('') + '</' + tag + '>';
      }
      if (b.table) {
        return '<table><thead><tr>' + b.table[0].map(function (c) { return '<th scope="col">' + fill(c, v) + '</th>'; }).join('') + '</tr></thead><tbody>' +
          b.table.slice(1).map(function (r) { return '<tr>' + r.map(function (c) { return '<td>' + (fill(c, v) || '&nbsp;') + '</td>'; }).join('') + '</tr>'; }).join('') +
          '</tbody></table>';
      }
      return '';
    }).join('');
  }

  function reqBox(p, st, t, v) {
    if (t.category === 'hemp') {
      return '<div class="req"><strong>Hemp:</strong> hemp businesses answer to the USDA or to the state hemp program that licenses them, not the cannabis regulator. ' +
        'Check your hemp license and your state hemp plan for any rule on this, and follow the stricter of the two.</div>';
    }
    if (!st) return '<div class="req"><strong>Your state:</strong> check your regulator’s current rules for anything this policy must include.</div>';
    var rules = rulesFor(st, p.id, t.category);
    if (!rules.length) {
      return '<div class="req"><strong>What ' + esc(st.name) + ' requires:</strong> we haven’t found a ' + esc(st.name) +
        ' rule that names this written policy for your license type. It is still good practice. Check ' + esc(st.regulator) + '’s current rules.</div>';
    }
    return rules.map(function (r) {
      var who = r.applies_to.map(function (c) { return CAT[c] || c; }).join(', ');
      return '<div class="req"><strong>What ' + esc(st.name) + ' requires' + (who ? ' (' + esc(who) + ')' : '') + ':</strong> ' +
        (r.required === 'required' ? 'a written policy is required' : 'inspectors expect to see this') + (r.citation ? ' under ' + esc(r.citation) : '') + '.' +
        (r.must.length ? '<ul>' + r.must.map(function (m) { return '<li>' + esc(m) + '</li>'; }).join('') + '</ul>' : '') +
        (r.src.length ? '<p>Source: ' + r.src.map(function (s) { return '<a href="' + esc(s.url) + '">' + esc(s.title) + '</a>'; }).join('; ') + '</p>' : '') + '</div>';
    }).join('');
  }

  function build() {
    var st = stateObj(), t = typeObj(), v = values();
    if (!stateSel.value) { status.textContent = 'Choose your state first (or “Hemp only”).'; stateSel.focus(); return; }
    var picked = [];
    document.querySelectorAll('input[name=pol]:checked').forEach(function (b) { picked.push(b.value); });
    var pols = D.templates.filter(function (p) { return picked.indexOf(p.id) >= 0; });
    if (!pols.length) { status.textContent = 'Tick at least one policy.'; return; }
    var today = new Date().toISOString().slice(0, 10);
    var html = '<h1>' + v.business + '</h1><p><strong>Policies and procedures manual</strong><br>' + esc(t.name) + ' · ' + v.state_name +
      ' · License ' + v.license + '<br>' + v.address + '<br>Effective ' + v.effective + ' · Next review ' + v.review_date +
      '<br>Compliance contact: ' + v.owner + ', ' + v.owner_title + ' · ' + v.phone + ' · ' + v.email + '</p>' +
      '<p><em>Built ' + today + ' with the free builder at the-reefer.com/cannabis-compliance-templates.html. Each policy is ready to adopt: fill the blanks, sign the adoption record and train your staff. ' +
      'Not legal advice. Where this manual and ' + v.regulator + '’s current rules differ, follow the rule and update the manual at the next review.</em></p>' +
      '<h2 style="break-before:auto">Contents</h2><ol>' + pols.map(function (p) { return '<li>' + esc(p.name) + '</li>'; }).join('') + '</ol>';
    pols.forEach(function (p, i) {
      html += '<h2>' + (i + 1) + '. ' + esc(p.name) + '</h2><p><strong>' + fill(p.summary, v) + '</strong></p>' +
        (p.risk ? '<div class="why"><p><strong>Why this policy exists:</strong> ' + fill(p.risk, v) + '</p>' + (p.tested ? '<p><strong>How it gets checked:</strong> ' + fill(p.tested, v) + '</p>' : '') + '</div>' : '') + reqBox(p, st, t, v);
      p.sections.forEach(function (s) { html += '<h3>' + fill(s.h, v) + '</h3>' + blocks(s.blocks, v); });
      if (size() === 'small' && p.small_operator) html += '<div class="small"><strong>For a small team:</strong> ' + fill(p.small_operator, v) + '</div>';
      if (p.records && p.records.length) html += '<h3>Records this policy creates</h3><ul>' + p.records.map(function (r) { return '<li>' + fill(r, v) + '</li>'; }).join('') + '</ul>';
      var fed = (p.source_ids || []).map(function (id) { return D.federal[id]; }).filter(Boolean);
      if (fed.length) html += '<p><small>Federal sources: ' + fed.map(function (s) { return '<a href="' + esc(s.url) + '">' + esc(s.title) + '</a>'; }).join('; ') + '</small></p>';
    });
    out.innerHTML = html;
    out.hidden = false; tools.hidden = false;
    status.textContent = 'Your manual is ready below: ' + pols.length + ' policies.';
    out.focus();
    if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({path: 'compliance-builder-built', title: 'Built a policy manual', event: true});
  }

  function download(name, type, text) {
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([text], {type: type}));
    a.download = name; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
  }
  function docHtml() {
    return '<!doctype html><html><head><meta charset="utf-8"><title>Policies and procedures</title><style>body{font:12pt Calibri,Arial,sans-serif;color:#111}' +
      'table{border-collapse:collapse;width:100%}th,td{border:1px solid #999;padding:4px;text-align:left;vertical-align:top}.req{background:#fff4dc;padding:6px}' +
      '.small{background:#e6f0e9;padding:6px}.why{border-left:4px solid #1d4a37;background:#f2f6f3;padding:6px 12px}h2{page-break-before:always}</style></head><body>' + out.innerHTML + '</body></html>';
  }
  function fileBase() {
    var n = (document.getElementById('f-business').value || 'cannabis').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
    return (n || 'cannabis') + '-policies';
  }

  stateSel.addEventListener('change', drawPolicies);
  document.querySelectorAll('input[name=type]').forEach(function (r) { r.addEventListener('change', drawPolicies); });
  $('cb-make').addEventListener('click', build);
  $('cb-print').addEventListener('click', function () { window.print(); });
  $('cb-word').addEventListener('click', function () { download(fileBase() + '.doc', 'application/msword', docHtml()); });
  $('cb-html').addEventListener('click', function () { download(fileBase() + '.html', 'text/html', docHtml()); });

  var q = new URLSearchParams(location.search);
  if (q.get('state') && D.states[q.get('state')]) stateSel.value = q.get('state');
  if (q.get('type')) { var r = document.querySelector('input[name=type][value="' + q.get('type').replace(/[^a-z-]/g, '') + '"]'); if (r) r.checked = true; }
  drawPolicies();
})();
