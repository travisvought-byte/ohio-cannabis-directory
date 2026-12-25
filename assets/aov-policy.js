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
    html += '<p class="note">Made with the free Ohio anything-of-value policy at the-reefer.com. Ready to adopt once your details are filled in and it is signed. Not legal advice.</p>';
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
    try {
      window.ReeferDocx.save(window.ReeferDocx.build({title: AOV.title, parts: [{el: out}]}), name + '-anything-of-value-policy');
      status.textContent = 'Your Word file is downloading. It opens in Word, Google Docs and Pages.' + window.ReeferDocx.tip();
    } catch (err) { status.textContent = 'The Word file could not be made in this browser. Use Print or save as PDF instead.'; }
  });
})();
