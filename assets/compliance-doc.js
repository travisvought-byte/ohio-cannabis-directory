// Print or download one compliance policy document (the-reefer.com). Nothing is sent or saved.
(function () {
  var doc = document.getElementById('doc'); if (!doc) return;
  var status = document.getElementById('d-status');
  function count(path) { if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({path: path, title: document.title, event: true}); }
  document.getElementById('d-print').addEventListener('click', function () { count('compliance-doc-print'); window.print(); });
  document.getElementById('d-word').addEventListener('click', function () {
    try {
      window.ReeferDocx.save(window.ReeferDocx.build({title: doc.getAttribute('aria-label') || document.title, parts: [{el: doc}]}), doc.getAttribute('data-file') || 'compliance-policy');
      if (status) status.textContent = 'Your Word file is downloading. It opens in Word, Google Docs and Pages.' + window.ReeferDocx.tip();
      count('compliance-doc-word');
    } catch (e) {
      if (status) status.textContent = 'The Word file could not be made in this browser. Use Print or save as PDF instead.';
    }
  });
})();
