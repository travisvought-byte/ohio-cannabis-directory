// After a deploy: checks the live bingo hall from outside, the way findbingo.org/play/ uses it.
// Usage: node tools/bingo-hall/check-live.mjs https://bingo-hall.<subdomain>.workers.dev
import * as B from './core.js';

const base = (process.argv[2] || '').replace(/\/$/, ''), origin = 'https://www.findbingo.org';
if (!/^https:\/\//.test(base)) { console.error('Give the hall\'s https address.'); process.exit(2); }
const ok = (c, m) => { if (!c) { console.error('FAIL: ' + m); process.exit(1); } console.log('ok: ' + m); };

const api = await (await fetch(base + '/api')).json();
ok(api.ok && api.name === 'Find Bingo Live', 'the hall answers');
const t0 = Date.now(), r = await fetch(base + '/api/game', {headers: {origin}}), t1 = Date.now(), gm = await r.json();
ok(r.headers.get('access-control-allow-origin') === origin, 'findbingo.org may read it');
ok(Math.abs(gm.now - (t0 + t1) / 2) < 5000 + (t1 - t0), 'its clock is right (within 5 seconds)');
ok(gm.game.n === B.gameAt(gm.now) && gm.game.pattern === B.patternOf(gm.game.n), 'it agrees on the game and its pattern');
ok(/^[0-9a-f]{64}$/.test(gm.game.seed) && B.order(gm.game.seed).length === 75, 'the game under way has its seed');
ok(/^[0-9a-f]{64}$/.test(gm.next.seal) && !gm.next.seed, 'the next game is sealed, its seed kept back');
const d = await (await fetch(base + '/api/deal', {method: 'POST', headers: {origin, 'content-type': 'application/json'}, body: JSON.stringify({g: gm.next.n, k: 1})})).json();
ok(d.ok && d.cards.length === 1 && /^[0-9a-f]{16}$/.test(d.cards[0].sig), 'it deals a card for the next game');

let ws;
try { ws = new WebSocket(base.replace(/^https/, 'wss') + '/api/hall', {headers: {origin}}); } catch (e) { ws = null; }
if (!ws) { console.log('skipped: this Node can\'t open a WebSocket with an origin'); process.exit(0); }
const hi = await new Promise(res => {
  const timer = setTimeout(() => res(null), 10000);
  ws.onmessage = e => { const m = JSON.parse(e.data); if (m.t === 'hi') { clearTimeout(timer); res(m); } };
  ws.onerror = () => { clearTimeout(timer); res(null); };
});
ok(hi && hi.game && typeof hi.online === 'number', 'the live room connects and says hello');
ws.close();
