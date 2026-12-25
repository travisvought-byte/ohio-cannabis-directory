// "Download the full set" on each state's compliance guide (the-reefer.com): gathers that state's policy pages for one
// kind of business into a single Word file, or prints them together. It only reads pages on this site and sends nothing.
(function () {
  var data = document.getElementById('set-data'), box = document.getElementById('set'); if (!data || !box) return;
  var D = JSON.parse(data.textContent), status = document.getElementById('set-status'), cache = {}, busy = false;
  function say(t) { status.textContent = t; }
  function count(path) { if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({path: path, title: document.title, event: true}); }
  function get(file) {
    if (cache[file]) return Promise.resolve(cache[file]);
    return fetch(file).then(function (r) { if (!r.ok) throw new Error(file); return r.text(); }).then(function (t) {
      var doc = new DOMParser().parseFromString(t, 'text/html').getElementById('doc');
      if (!doc) throw new Error(file);
      cache[file] = document.importNode(doc, true); return cache[file];
    });
  }
  function gather(files) { // four at a time, so a phone on a slow connection still gets there
    var out = [], next = 0, done = 0;
    function one() {
      if (next >= files.length) return Promise.resolve();
      var i = next++;
      return get(files[i][1]).then(function (el) { out[i] = {el: el, title: files[i][0]}; done++; say('Getting the policies: ' + done + ' of ' + files.length + '.'); return one(); });
    }
    return Promise.all([one(), one(), one(), one()]).then(function () { return out; });
  }
  function run(id, print) {
    if (busy) return;
    var t = D.types.filter(function (q) { return q.id === id; })[0]; if (!t) return;
    var files = t.docs.map(function (i) { return D.docs[i]; });
    busy = true; say('Getting ' + files.length + ' policies.');
    var title = D.state + ' ' + D.kind + ' policies and procedures: ' + t.name;
    gather(files).then(function (parts) {
      if (print) {
        var old = document.getElementById('set-print'); if (old) old.remove();
        var hold = document.createElement('div'); hold.id = 'set-print';
        hold.innerHTML = '<h1></h1><ol></ol>'; hold.firstChild.textContent = title;
        parts.forEach(function (p) {
          var li = document.createElement('li'); li.textContent = p.title; hold.childNodes[1].appendChild(li);
          var c = p.el.cloneNode(true); c.removeAttribute('id'); c.className = 'pdoc'; hold.appendChild(c);
        });
        document.body.appendChild(hold); document.body.classList.add('printing-set');
        var clean = function () { document.body.classList.remove('printing-set'); hold.remove(); window.removeEventListener('afterprint', clean); };
        window.addEventListener('afterprint', clean);
        say('Your set is ready to print: ' + parts.length + ' policies.'); count('compliance-set-print'); window.print();
      } else {
        var bytes = window.ReeferDocx.build({title: title, parts: parts, cover: {title: title, lines: [
          'Business: __________', 'License: __________', 'Person responsible for compliance: __________', 'Adopted on: __________',
          'Each policy starts on its own page with the state’s rule and its source. Fill in the blanks, sign the adoption record in each policy, and train your staff.'],
          note: 'Free from the-reefer.com, checked ' + D.checked + '. This is not legal advice.'}});
        window.ReeferDocx.save(bytes, D.file + '-' + t.id.replace(/^hemp-/, '') + '-policies');
        say('Your Word file with ' + parts.length + ' policies is downloading. It opens in Word, Google Docs and Pages.' + window.ReeferDocx.tip()); count('compliance-set-word');
      }
    }).catch(function () { say('Some policies did not load. Check your connection and try again, or open them one at a time from the list below.'); })
      .then(function () { busy = false; });
  }
  box.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('button[data-set]') : null;
    if (b) run(b.getAttribute('data-set'), b.hasAttribute('data-print'));
  });
})();
