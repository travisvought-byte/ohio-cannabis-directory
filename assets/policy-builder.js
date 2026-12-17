// Policy builder (compliance.html). Everything happens in this browser: nothing typed here is sent or saved.
// POL (data/compliance-policies.json) and AOV (data/anything-of-value-template.json) are written into the page by build_compliance.py.
(function () {
  var form = document.getElementById('builder-form');
  if (!form) return;
  var out = document.getElementById('builder-output');
  var status = document.getElementById('builder-status');
  var typeSel = document.getElementById('b-type');
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); };
  var val = function (id, fallback) { var v = (document.getElementById(id).value || '').trim(); return v ? esc(v) : fallback; };
  var bold = function (s) { return s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>'); };

  function applies(policy, type) { return !!(policy.rules && policy.rules[type]); }

  function tick() {
    var type = typeSel.value;
    POL.policies.forEach(function (p) {
      var box = document.getElementById('b-pol-' + p.id);
      if (!box) return;
      var on = applies(p, type) || p.id === 'anything-of-value';
      box.checked = applies(p, type) && p.id !== 'transport';
      box.disabled = !on;
      box.closest('label').classList.toggle('na', !on);
    });
  }
  typeSel.addEventListener('change', tick);
  tick();

  function fill(text, v) {
    return text.replace(/\{(\w+)\}/g, function (m, k) { return v[k] !== undefined ? v[k] : m; });
  }

  function blocks(list, v) {
    return list.map(function (b) {
      if (b.h) return '<h3>' + esc(fill(b.h, v)) + '</h3>';
      if (b.p) return '<p>' + bold(fill(esc(b.p), v)) + '</p>';
      if (b.ul || b.ol) {
        var tag = b.ul ? 'ul' : 'ol';
        return '<' + tag + '>' + (b.ul || b.ol).map(function (i) { return '<li>' + bold(fill(esc(i), v)) + '</li>'; }).join('') + '</' + tag + '>';
      }
      if (b.table) {
        var head = b.table[0], rows = b.table.slice(1);
        return '<table><thead><tr>' + head.map(function (c) { return '<th scope="col">' + esc(c) + '</th>'; }).join('') + '</tr></thead><tbody>' +
          rows.map(function (r) { return '<tr>' + r.map(function (c) { return '<td>' + (fill(esc(c), v) || '&nbsp;') + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table>';
      }
      return '';
    }).join('');
  }

  function header(title, v) {
    return '<h2>' + esc(title) + '</h2><p class="doc-meta">' + v.company + (v.trade ? ' (' + v.trade + ')' : '') + ' · ' + v.typeName +
      (v.license ? ' · License ' + v.license : '') + (v.address ? ' · ' + v.address : '') + '<br>Effective ' + v.effective +
      ' · Owner: ' + v.officer + (v.contact ? ' · ' + v.contact : '') + '</p>';
  }

  function outline(p, v) {
    var rule = p.rules[v.type];
    var basis = p.id === 'bank' ? 'what banks and credit unions review under FinCEN guidance ' + esc(rule)
      : 'the written policies and procedures Ohio requires under ' + (rule.indexOf('ORC') === 0 ? '' : 'OAC ') + esc(rule);
    var body = '<h3>1. Purpose</h3><p>' + v.company + ' keeps this policy to cover ' + esc(p.covers.charAt(0).toLowerCase() + p.covers.slice(1)) + ' It meets ' + basis + '.</p>' +
      '<h3>2. Who it covers</h3><p>Every owner, officer, employee and contractor of ' + v.company + (v.address ? ' at ' + v.address : '') + '.</p>' +
      '<h3>3. Who is responsible</h3><p>' + v.officer + ' owns this policy, keeps it current and answers questions about it.</p>' +
      '<h3>4. Procedure</h3><p>Replace each bracket with how ' + v.company + ' actually does it: who does it, when, and what record it leaves.</p><ol>' +
      p.elements.map(function (e) { return '<li><strong>' + esc(e) + ':</strong> [describe]</li>'; }).join('') + '</ol>' +
      (p.id === 'bank' ? '' : '<h3>5. Records</h3><p>Keep this policy, each version with its adoption date, and every record it produces, as OAC 1301:18-3-14 requires.</p>') +
      '<h3>' + (p.id === 'bank' ? '5' : '6') + '. Training and review</h3><p>Staff are trained on this policy before they start the work it covers and whenever it changes, and the training is recorded. ' +
      v.officer + ' reviews it at least once a year and whenever the rule changes. Changes are approved by ' + v.approver + ' and dated.</p>' +
      '<p>Approved by: ______________________  Date: ____________</p>';
    return header(p.name + ' Policy and Procedure', v) + body;
  }

  function build() {
    var type = typeSel.value;
    var v = {
      type: type,
      typeName: esc(typeSel.options[typeSel.selectedIndex].text),
      company: val('b-company', '[Company]'),
      trade: val('b-trade', ''),
      license: val('b-license', ''),
      address: val('b-address', ''),
      officer: val('b-officer', '[Compliance Officer, name and title]'),
      contact: val('b-contact', ''),
      approver: val('b-approver', '[CEO / general manager]'),
      report_to: val('b-report', '[ownership / the board]'),
      alternate: val('b-alternate', '[alternate contact]'),
      log_days: val('b-logdays', '5'),
      train_days: val('b-traindays', '30'),
      effective: val('b-effective', '[date]')
    };
    v.officer_plain = v.officer;
    var chosen = POL.policies.filter(function (p) { var b = document.getElementById('b-pol-' + p.id); return b && b.checked && !b.disabled && (p.rules[type] || p.id === 'anything-of-value'); });
    if (!chosen.length) { status.textContent = 'Pick at least one policy.'; return null; }
    var docs = chosen.map(function (p) {
      if (p.id === 'anything-of-value') {
        return header(AOV.title, v) + '<p><strong>Legal basis:</strong> ' + esc(AOV.legal_basis) + '</p>' + blocks(AOV.blocks, {company: v.company, officer: v.officer, log_days: v.log_days, train_days: v.train_days, report_to: v.report_to, alternate: v.alternate, approver: v.approver});
      }
      if (!p.rules[type]) return null;
      return outline(p, v);
    });
    var note = '<p class="doc-note">Draft made with the free policy builder at ohioweed.org/compliance.html. A starting point, not legal advice: check each rule as it stands today and have counsel review before you adopt.</p>';
    out.innerHTML = note + docs.map(function (d) { return '<article class="policy-doc">' + d + '</article>'; }).join('');
    out.hidden = false;
    document.getElementById('builder-actions').hidden = false;
    status.textContent = chosen.length + (chosen.length === 1 ? ' draft is' : ' drafts are') + ' ready below. Nothing you typed has left this page.';
    out.focus();
    return v;
  }

  form.addEventListener('submit', function (e) { e.preventDefault(); build(); });

  document.getElementById('b-download').addEventListener('click', function () {
    var name = (document.getElementById('b-company').value || 'policies').trim().replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'policies';
    // Tags are written as \x3c so the page builder never mistakes this string for the page's own head or body.
    var docHtml = '\x3chtml>\x3chead>\x3cmeta charset="utf-8">\x3ctitle>Policies\x3c/title>\x3cstyle>body{font:11pt Calibri,Arial,sans-serif}table{border-collapse:collapse}td,th{border:1px solid #999;padding:4px;vertical-align:top}h2{page-break-before:always}article:first-of-type h2{page-break-before:auto}\x3c/style>\x3c/head>\x3cbody>' + out.innerHTML + '\x3c/body>\x3c/html>';
    var blob = new Blob(['\ufeff', docHtml], {type: 'application/msword'});
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name + '-policies.doc';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    status.textContent = 'Downloaded ' + a.download + '. It opens in Word or Google Docs.';
  });
  document.getElementById('b-print').addEventListener('click', function () { document.body.classList.add('printing-policies'); window.print(); });
  window.addEventListener('afterprint', function () { document.body.classList.remove('printing-policies'); });
})();
