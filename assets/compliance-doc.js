// Print or download one compliance policy document (the-reefer.com). Nothing is sent or saved.
(function () {
  var doc = document.getElementById('doc'); if (!doc) return;
  function count(path) { if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({path: path, title: document.title, event: true}); }
  document.getElementById('d-print').addEventListener('click', function () { count('compliance-doc-print'); window.print(); });
  document.getElementById('d-word').addEventListener('click', function () {
    var html = '<!doctype html><html><head><meta charset="utf-8"><title>' + document.title + '</title><style>body{font:12pt Calibri,Arial,sans-serif;color:#111}' +
      'table{border-collapse:collapse;width:100%}th,td{border:1px solid #999;padding:4px;text-align:left;vertical-align:top}.req{background:#fff4dc;padding:6px}' +
      '.small{background:#e6f0e9;padding:6px}.why{border-left:4px solid #1d4a37;background:#f2f6f3;padding:6px 12px}</style></head><body>' + doc.innerHTML + '</body></html>';
    var a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([html], {type: 'application/msword'}));
    a.download = (doc.getAttribute('data-file') || 'cannabis-policy') + '.doc'; document.body.appendChild(a); a.click();
    setTimeout(function () { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    count('compliance-doc-word');
  });
})();
