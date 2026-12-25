// Letter to lawmakers (state compliance pages on the-reefer.com). The visitor's own letter, in their voice.
// Everything happens in this browser: nothing typed here is sent or saved.
(function () {
  var dataEl = document.getElementById('letter-data');
  if (!dataEl) return;
  var D = JSON.parse(dataEl.textContent);
  var $ = function (id) { return document.getElementById(id); };
  var text = $('l-text'), status = $('l-status');
  var hemp = D.kind === 'hemp', word = hemp ? 'hemp' : 'cannabis', Word = hemp ? 'Hemp' : 'Cannabis';
  var WHO = hemp ? {run: 'I run a hemp business', work: 'I work in the hemp industry', patient: 'I buy hemp products', care: 'I care about how hemp is regulated'} : {run: 'I run a licensed cannabis business', work: 'I work in the cannabis industry', apply: 'I am working to get a cannabis license',
    patient: 'I am a cannabis patient and customer', care: 'I care about how cannabis is regulated'};

  function make() {
    var picked = [];
    document.querySelectorAll('input[name=pain]:checked').forEach(function (b) { picked.push(b.value); });
    var issues = D.issues.filter(function (i) { return picked.indexOf(i.id) >= 0; });
    if (!issues.length) { status.textContent = 'Tick at least one issue.'; return; }
    var town = $('l-town').value.trim(), name = $('l-name').value.trim();
    var who = WHO[$('l-who').value] || WHO.care;
    var lines = ['Dear [lawmaker’s name],', '',
      who + ' in ' + D.state + (town ? ', in ' + town : '') + ', and I am writing about how the state’s ' + word + ' rules work in real life.', ''];
    issues.forEach(function (i) {
      lines.push(i.title + '. ' + i.problem);
      if (i.ideas.length) lines.push('One change that would help: ' + i.ideas[0]);
      lines.push('[Add what this costs you or your business, in your own words.]', '');
    });
    lines.push('I would like to know where you stand, and whether you would support a change like this.', '', 'Thank you,', name || '[Your name]', town ? town : '[Your town]');
    text.value = lines.join('\n');
    $('l-mail').href = 'mailto:?subject=' + encodeURIComponent(Word + ' rules in ' + D.state) + '&body=' + encodeURIComponent(text.value);
    status.textContent = 'Your letter is ready to edit below.';
    text.focus();
  }
  $('l-make').addEventListener('click', make);
  text.addEventListener('input', function () {
    $('l-mail').href = 'mailto:?subject=' + encodeURIComponent(Word + ' rules in ' + D.state) + '&body=' + encodeURIComponent(text.value);
  });
  $('l-copy').addEventListener('click', function () {
    if (!text.value) make();
    (navigator.clipboard ? navigator.clipboard.writeText(text.value) : Promise.reject()).then(
      function () { status.textContent = 'Copied. Paste it into an email or the lawmaker’s contact form.'; },
      function () { text.select(); status.textContent = 'Selected. Press Ctrl+C (or Command+C) to copy.'; });
  });
  $('l-print').addEventListener('click', function () {
    if (!text.value) make();
    var w = window.open('', '_blank');
    if (!w) { status.textContent = 'Your browser blocked the print window. Copy the letter instead.'; return; }
    w.document.write('<pre style="font:14pt Georgia,serif;white-space:pre-wrap">' + text.value.replace(/[&<>]/g, function (c) { return {'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]; }) + '</pre>');
    w.document.close(); w.focus(); w.print();
  });
})();
