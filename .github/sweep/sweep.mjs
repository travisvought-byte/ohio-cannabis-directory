// Temporary live sweep: axe-core (WCAG 2.x A/AA) at phone width, sideways scroll, load weight.
import { chromium } from 'playwright';
import fs from 'node:fs';
const axeSrc = fs.readFileSync(new URL('../../node_modules/axe-core/axe.min.js', import.meta.url), 'utf8');
const urls = fs.readFileSync(new URL('./urls.txt', import.meta.url), 'utf8').split('\n').map(s => s.trim()).filter(Boolean);
const browser = await chromium.launch();
const out = [];
for (const url of urls) {
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, bypassCSP: true,
    userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1' });
  const page = await ctx.newPage();
  const errors = [];
  page.on('pageerror', e => errors.push(String(e).slice(0, 160)));
  const bad = [];
  page.on('response', r => { if (r.status() >= 400 && !/goatcounter|googlesyndication|doubleclick|google-analytics/.test(r.url())) bad.push(`${r.status()} ${r.url().slice(0, 140)}`); });
  const rec = { url };
  try {
    const t0 = Date.now();
    const resp = await page.goto(url, { waitUntil: 'load', timeout: 45000 });
    rec.status = resp ? resp.status() : 0;
    rec.final = page.url();
    rec.loadMs = Date.now() - t0;
    await page.waitForTimeout(1500);
    rec.kb = await page.evaluate(() => Math.round(performance.getEntriesByType('resource').concat(performance.getEntriesByType('navigation')).reduce((a, e) => a + (e.transferSize || e.encodedBodySize || 0), 0) / 1024));
    rec.overflow = await page.evaluate(() => {
      const w = document.documentElement.clientWidth;
      const sw = document.documentElement.scrollWidth;
      const wide = [];
      if (sw > w + 2) for (const el of document.querySelectorAll('body *')) {
        const r = el.getBoundingClientRect();
        if (r.right > w + 2 && r.width > 0 && getComputedStyle(el).position !== 'fixed') {
          let sc = el.parentElement, clipped = false;
          while (sc) { const o = getComputedStyle(sc).overflowX; if (o === 'auto' || o === 'scroll' || o === 'hidden') { clipped = true; break; } sc = sc.parentElement; }
          if (!clipped) wide.push(`${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}${el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : ''} ${Math.round(r.right)}px`);
        }
        if (wide.length > 6) break;
      }
      if (sw > w + 2) { for (const el of document.querySelectorAll('*')) { const r = el.getBoundingClientRect(); if (Math.abs(r.right - sw) < 4 || (r.right > w + 2 && r.right <= sw + 2 && el.scrollWidth > el.clientWidth + 2)) wide.push(`near:${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}${typeof el.className === 'string' && el.className ? '.' + el.className.trim().split(/\s+/).slice(0, 3).join('.') : ''} L${Math.round(r.left)} R${Math.round(r.right)} sw${el.scrollWidth} cw${el.clientWidth} pos:${getComputedStyle(el).position}`); if (wide.length > 20) break; } }
      return { clientWidth: w, scrollWidth: sw, wide };
    });
    await page.addScriptTag({ content: axeSrc });
    const res = await page.evaluate(async () => {
      const r = await axe.run(document, { runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] }, resultTypes: ['violations'] });
      return r.violations.map(v => ({ id: v.id, impact: v.impact, n: v.nodes.length,
        nodes: v.nodes.slice(0, 4).map(n => ({ t: n.target.join(' ').slice(0, 120), h: n.html.slice(0, 160), s: (n.any[0] && n.any[0].message || '').slice(0, 160) })) }));
    });
    rec.axe = res;
  } catch (e) { rec.error = String(e).slice(0, 200); }
  rec.jsErrors = errors.slice(0, 3);
  rec.bad = [...new Set(bad)].slice(0, 8);
  out.push(rec);
  await ctx.close();
  console.log('SWEEP ' + JSON.stringify(rec));
}
await browser.close();
fs.writeFileSync('sweep-results.json', JSON.stringify(out, null, 1));
