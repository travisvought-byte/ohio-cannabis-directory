// Travis's field comments (owner direction, December 7, 2026): short, plain notes on what usually happens, what to
// check and what nobody says, named for the collector's "field comment" on an intelligence report. Off until the
// reader turns them on with the switch under the page title. It stores nothing in the browser, so the switch starts
// off on every page. Nothing is read or sent. Loaded by assets/analytics.js; pages without comments are left untouched.
//
// To add a comment: add an entry to COMMENTS with the page file name ("index.html" for the home page), a title,
// the text, and an official source for any factual claim, then set CHECKED to the day you read the sources.
(function () {
  'use strict';
  if (window.fieldCommentsLoaded) return;
  window.fieldCommentsLoaded = true;

  var LABEL = "Travis's field comments", ONE = "Field comment:", KEY = "reefer-field-comments", CHECKED = "2026-12-07";
  var HOSTS = /^(www\.)?(the-reefer\.com|ohioweed\.org|localhost|127\.0\.0\.1|[\w-]+\.github\.io)$/;
  var COMMENTS = [
    {"page": "expungement.html", "title": "Map every case before you file anything", "text": "People get one case sealed and find out later that an old one in another county still shows up on background checks. Before you file, list every case you have ever had: the court, the case number and how it ended. If you are not sure you have them all, your own BCI criminal history is the fullest list. Then work through them one at a time, because each court handles its own cases.", "sources": [["Ohio Attorney General: request your own criminal record", "https://www.ohioattorneygeneral.gov/Individuals-and-Families/Consumers/Requesting-Your-Own-Criminal-Records"]]},
    {"page": "buyer-guide.html", "title": "Keep your own notes. Your memory is the worst source you have.", "text": "Write down what you bought, the strain or product name, how much you used and how it went. After a few visits you will have better information about what works for you than any budtender or review can give you, and you will stop paying twice for the same mistake. A note on your phone is enough.", "sources": []},
    {"page": "knowledge.html", "title": "Check where it came from before you check what it is", "text": "Since March 2026, Ohio only allows intoxicating hemp products to be sold by licensed dispensaries. If a gas station or smoke shop is selling something that promises a high, ask yourself who tested it and who answers for it if something is wrong. Licensed products carry the state's seal and come from tested, licensed facilities.", "sources": [["Ohio Division of Cannabis Control: intoxicating hemp ban in effect", "https://com.ohio.gov/about-us/media-center/news/intoxicating-hemp-ban-in-effect"], ["Ohio Revised Code 928.01: hemp definitions", "https://codes.ohio.gov/ohio-revised-code/section-928.01"]]},
    {"page": "advocacy.html", "title": "Show up where the decision is actually made", "text": "A social post reaches people who already agree with you. Bills change in committee, and rules change in the comment period and at JCARR. Find the committee that has the bill, read the hearing notice, and send written testimony before the deadline. Short, specific and on the record beats long and angry.", "sources": [["Ohio House committees", "https://ohiohouse.gov/committees"], ["Ohio Senate committees", "https://ohiosenate.gov/committees/about"], ["JCARR: frequently asked questions", "https://www.jcarr.state.oh.us/support/frequently-asked-questions"]]},
    {"page": "lawmakers.html", "title": "Lead with your address, then one ask", "text": "Lawmakers' offices sort contacts by whether the person lives in the district. Put your town or street in the first line, say you vote there, and make one clear ask: a bill number and yes or no. Then ask the staffer what the member's position is and write down the answer and the date. That answer is something you can hold them to later.", "sources": [["Ohio General Assembly: district maps", "https://legislature.ohio.gov/members/district-maps"]]}
  ];

  if (!HOSTS.test(location.hostname)) return;
  var here = location.pathname.replace(/^\//, '');
  if (/\.github\.io$/.test(location.hostname)) here = here.replace(/^[^\/]+\//, ''); // project preview: drop the repo name
  if (here === '' || /\/$/.test(here)) here += 'index.html';
  var mine = COMMENTS.filter(function (c) { return here === c.page; });
  if (!mine.length) return;
  var h1 = document.querySelector('main h1') || document.querySelector('h1');
  if (!h1) return;

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  var css = '.fc-bar{margin:12px 0 4px}' +
    '.fc-toggle{display:inline-flex;align-items:center;gap:8px;min-height:44px;padding:8px 16px;background:#fff;color:#1b2a4a;border:2px solid #1b2a4a;border-radius:999px;font:700 16px/1.2 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;cursor:pointer}' +
    '.fc-toggle:hover{background:#eef2f8}.fc-toggle:focus-visible{outline:3px solid #b3261e;outline-offset:3px}' +
    '.fc-state{font-size:13px;padding:2px 8px;border-radius:999px;background:#e8e8e8;color:#1a1a1a;text-transform:uppercase;letter-spacing:.05em}' +
    '.fc-toggle[aria-pressed=true] .fc-state{background:#1b2a4a;color:#fff}' +
    '.fc-note{margin:14px 0;padding:12px 16px;background:#fff;color:#1a1a1a;border:2px solid #1b2a4a;border-left:10px solid #1b2a4a;border-radius:8px;font-size:16px;line-height:1.55;text-align:left}' +
    '.fc-note[hidden]{display:none}.fc-note p{margin:.35em 0;color:#1a1a1a;max-width:none}' +
    '.fc-note .fc-k{font-weight:700;color:#b3261e;text-transform:uppercase;letter-spacing:.06em;font-size:13px}' +
    '.fc-note .fc-t{font-weight:700;font-size:18px;color:#1b2a4a}.fc-note .fc-src{font-size:14px;color:#4a4a4a}.fc-note .fc-src a{color:#1b4f9c}' +
    '.fc-sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap}' +
    '@media print{.fc-bar{display:none}}@media (forced-colors:active){.fc-note,.fc-toggle{border-color:CanvasText}}';
  var style = el('style');
  style.textContent = css;
  document.head.appendChild(style);

  var bar = el('p', 'fc-bar'), btn = el('button', 'fc-toggle'), live = el('span', 'fc-sr');
  btn.type = 'button';
  btn.setAttribute('aria-pressed', 'false');
  btn.appendChild(el('span', '', LABEL));
  var state = el('span', 'fc-state', 'Off');
  state.setAttribute('aria-hidden', 'true');
  btn.appendChild(state);
  live.setAttribute('role', 'status');
  bar.appendChild(btn);
  bar.appendChild(live);

  var notes = mine.map(function (c, i) {
    var box = el('div', 'fc-note'), id = 'fc-t-' + i;
    box.setAttribute('role', 'note');
    box.setAttribute('aria-labelledby', id);
    box.hidden = true;
    box.appendChild(el('p', 'fc-k', ONE));
    var t = el('p', 'fc-t', c.title);
    t.id = id;
    box.appendChild(t);
    box.appendChild(el('p', '', c.text));
    if (c.sources && c.sources.length) {
      var src = el('p', 'fc-src', 'Sources: ');
      c.sources.forEach(function (s, j) {
        if (j) src.appendChild(document.createTextNode(' · '));
        var a = el('a', '', s[0]);
        a.href = s[1];
        a.rel = 'noopener';
        src.appendChild(a);
      });
      src.appendChild(document.createTextNode('. Checked ' + CHECKED + '.'));
      box.appendChild(src);
    }
    return box;
  });

  // The switch goes under the title (after its lede paragraph, if one follows), the comments right after it.
  var anchor = h1.nextElementSibling && h1.nextElementSibling.tagName === 'P' ? h1.nextElementSibling : h1;
  anchor.insertAdjacentElement('afterend', bar);
  var after = bar;
  notes.forEach(function (n) { after.insertAdjacentElement('afterend', n); after = n; });

  function saved() { return false; } // this site keeps nothing in the browser: the switch starts off on every page
  function show(on, say) {
    btn.setAttribute('aria-pressed', on ? 'true' : 'false');
    state.textContent = on ? 'On' : 'Off';
    notes.forEach(function (n) { n.hidden = !on; });
    if (say) live.textContent = on ? LABEL + ' on: ' + notes.length + ' on this page.' : LABEL + ' off.';
  }
  show(saved(), false);
  btn.addEventListener('click', function () {
    var on = btn.getAttribute('aria-pressed') !== 'true';
    show(on, true);
  });
}());
