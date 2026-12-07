// Travis's field comments: the switch is off by default, shows and hides every note on the page,
// is a real toggle button, stores nothing, and does nothing on pages without comments.
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const { JSDOM } = require('jsdom');

const root = path.join(__dirname, '..');
const code = fs.readFileSync(path.join(root, 'assets/field-comments.js'), 'utf8');

function load(file, url) {
  const html = fs.readFileSync(path.join(root, file), 'utf8').replace(/<script[\s\S]*?<\/script>/g, '');
  const dom = new JSDOM(html, { url, runScripts: 'outside-only' });
  dom.window.eval(code);
  return dom.window;
}

let w = load('expungement.html', 'https://the-reefer.com/expungement.html');
let btn = w.document.querySelector('.fc-toggle');
assert.ok(btn, 'switch on a page with comments');
assert.strictEqual(btn.getAttribute('aria-pressed'), 'false', 'off by default');
assert.ok(btn.textContent.includes("Travis's field comments"), 'switch is labeled');
const notes = [...w.document.querySelectorAll('.fc-note')];
assert.ok(notes.length >= 1 && notes.every((n) => n.hidden), 'notes hidden while off');
assert.ok(notes.every((n) => n.getAttribute('role') === 'note' && n.querySelector('a[href^="https://"]')), 'notes cite sources');
btn.click();
assert.strictEqual(btn.getAttribute('aria-pressed'), 'true');
assert.ok(notes.every((n) => !n.hidden), 'notes shown while on');
assert.ok(w.document.querySelector('[role=status]').textContent.includes('on'), 'change announced');
assert.strictEqual(w.localStorage.length, 0, 'nothing stored in the browser');

w = load('index.html', 'https://the-reefer.com/');
assert.strictEqual(w.document.querySelector('.fc-toggle'), null, 'no switch where there are no comments');

const pages = [...code.matchAll(/"page": "([^"]+)"/g)].map((m) => m[1]);
for (const p of pages) assert.ok(fs.existsSync(path.join(root, p)), 'comment page exists: ' + p);
console.log('PASS: field comments switch, ' + pages.length + ' comments on pages that exist.');
