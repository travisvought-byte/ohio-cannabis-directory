// Ohio anything-of-value policy (ohio-anything-of-value-policy.html). Everything happens in this browser: nothing typed here is sent or saved.
// The policy text is data/anything-of-value-template.json, written into the page by compliance_hub.py as #aov-data.
(function () {
  var dataEl = document.getElementById('aov-data');
  var form = document.getElementById('aov-form');
  var out = document.getElementById('aov-out');
  if (!dataEl || !form || !out) return;
  var AOV = JSON.parse(dataEl.textContent);
  var status = document.getElementById('aov-status');
  var esc = function (s) { return String(s).replace(/[&<>"']/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]; }); };
  var bold = function (s) { return s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>'); };
  var BLANK = '__________';
  var DEFAULTS = {log_days: '5', train_days: '30'};

  function values() {
    var v = {};
    form.querySelectorAll('[data-fill]').forEach(function (el) {
      var k = el.getAttribute('data-fill');
      var t = (el.value || '').trim();
      v[k] = t ? esc(t) : (DEFAULTS[k] || BLANK);
    });
    return v;
  }
  function fill(text, v) { return text.replace(/\{(\w+)\}/g, function (m, k) { return v[k] !== undefined ? v[k] : BLANK; }); }

  function render() {
    var v = values();
    var html = '<h1>' + esc(AOV.title) + '</h1><p class="meta">' + v.company + (v.license !== BLANK ? ' · License ' + v.license : '') +
      '<br>Adopted ' + v.effective + ' · Owner: ' + v.officer + '</p><p><strong>Legal basis:</strong> ' + esc(AOV.legal_basis) + '</p>';
    html += AOV.blocks.map(function (b) {
      if (b.h) return '<h2>' + esc(fill(b.h, v)) + '</h2>';
      if (b.p) return '<p>' + bold(fill(esc(b.p), v)) + '</p>';
      if (b.ul || b.ol) {
        var tag = b.ul ? 'ul' : 'ol';
        return '<' + tag + '>' + (b.ul || b.ol).map(function (i) { return '<li>' + bold(fill(esc(i), v)) + '</li>'; }).join('') + '</' + tag + '>';
      }
      if (b.table) {
        var head = b.table[0], rows = b.table.slice(1);
        return '<div class="tw"><table><thead><tr>' + head.map(function (c) { return '<th scope="col">' + esc(c) + '</th>'; }).join('') + '</tr></thead><tbody>' +
          rows.map(function (r) { return '<tr>' + r.map(function (c) { return '<td>' + (fill(esc(c), v) || '&nbsp;') + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table></div>';
      }
      return '';
    }).join('');
    html += '<p class="note">Made with the free Ohio anything-of-value policy at the-reefer.com. A starting point, not legal advice: check the rule as it stands and have counsel review before you adopt.</p>';
    out.innerHTML = html;
    return v;
  }

  form.addEventListener('input', render);
  form.addEventListener('submit', function (e) { e.preventDefault(); render(); out.focus(); });
  render();

  document.getElementById('aov-print').addEventListener('click', function () { render(); window.print(); });
  document.getElementById('aov-word').addEventListener('click', function () {
    render();
    var name = (form.querySelector('[data-fill="company"]').value || 'anything-of-value').trim().replace(/[^A-Za-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'anything-of-value';
    // Tags are written as \x3c so the page builder never mistakes this string for the page's own head or body.
    var doc = '\x3chtml>\x3chead>\x3cmeta charset="utf-8">\x3ctitle>' + esc(AOV.title) + '\x3c/title>\x3cstyle>body{font:11pt Calibri,Arial,sans-serif}table{border-collapse:collapse}td,th{border:1px solid #999;padding:4px;vertical-align:top}\x3c/style>\x3c/head>\x3cbody>' + out.innerHTML + '\x3c/body>\x3c/html>';
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob(['\ufeff', doc], {type: 'application/msword'}));
    a.download = name + '-anything-of-value-policy.doc';
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
    status.textContent = 'Downloaded ' + a.download + '. It opens in Word or Google Docs.';
  });
})();
