// Find Bingo Live: the shared rules (golden values that must match the copy in findbingo.org's play page) and the
// bingo-hall server, run in Node with an in-memory SQLite database standing in for the Durable Object's storage.
import assert from 'node:assert/strict';
import path from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {fileURLToPath, pathToFileURL} from 'node:url';

const DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'tools', 'bingo-hall');
const B = await import(pathToFileURL(path.join(DIR, 'core.js')).href);
const W = await import(pathToFileURL(path.join(DIR, 'worker.js')).href);

/* ---------- golden values: the same numbers are checked in vhg-veteran-resident-guide/tests/findbingo.cjs ---------- */
const SEED = '00112233445566778899aabbccddeeff00112233445566778899aabbccddeeff';
assert.deepEqual(B.card(1), [9, 16, 39, 51, 63, 6, 26, 36, 52, 72, 14, 28, 0, 57, 74, 1, 30, 37, 59, 71, 7, 18, 34, 53, 64]);
assert.deepEqual(B.card(48213), [9, 22, 45, 53, 61, 13, 20, 34, 57, 75, 5, 18, 0, 48, 71, 12, 16, 32, 54, 66, 4, 27, 35, 49, 74]);
assert.deepEqual(B.order(SEED), [23, 39, 47, 51, 48, 27, 17, 7, 5, 56, 40, 8, 61, 58, 41, 20, 55, 60, 46, 66, 69, 29, 59, 4, 53, 33, 44, 68, 64, 28, 10, 12, 21, 3, 25, 14, 38, 42, 74, 62, 65, 35, 50, 11, 6, 72, 37, 34, 1, 52, 43, 73, 54, 9, 18, 31, 13, 36, 45, 70, 2, 16, 71, 24, 67, 49, 75, 63, 32, 30, 57, 15, 22, 26, 19]);
assert.deepEqual(['line', 'stamp', 'corners', 'two'].map(p => B.completes(B.card(48213), B.order(SEED), p)), [54, 62, 54, 57]);
assert.deepEqual(B.winning(B.card(48213), B.order(SEED), 'line', 54), [0, 6, 12, 18, 24]);
assert.equal(B.winning(B.card(48213), B.order(SEED), 'line', 53), null);
const at = iso => Date.parse(iso) / B.SLOT;
assert.equal(B.patternOf(at('2026-11-29T16:00:00Z')), 'stamp', '11 AM Eastern (standard time)');
assert.equal(B.patternOf(at('2026-11-29T20:00:00Z')), 'corners', '3 PM Eastern');
assert.equal(B.patternOf(at('2026-11-30T00:00:00Z')), 'two', '7 PM Eastern');
assert.equal(B.patternOf(at('2026-07-04T15:00:00Z')), 'stamp', '11 AM Eastern (daylight time)');
assert.equal(B.patternOf(at('2026-11-29T16:15:00Z')), 'line');
assert.equal(B.closesAt(0, null), 530000);
assert.equal(B.closesAt(0, 30), 229000);
assert.deepEqual([B.called(0, 4999), B.called(0, 5000), B.called(0, 11999), B.called(0, 12000), B.called(0, 10 * 60000)], [0, 1, 1, 2, 75]);
assert.equal(B.letter(1) + B.letter(16) + B.letter(45) + B.letter(46) + B.letter(75), 'BINGO');

/* ---------- every card and every draw is a fair one ---------- */
for (let s = 1; s <= 3000; s += 7) {
  const c = B.card(s);
  assert.equal(c[12], 0);
  assert.equal(new Set(c).size, 25);
  c.forEach((v, i) => { if (i !== 12) assert(v >= (i % 5) * 15 + 1 && v <= (i % 5) * 15 + 15, 'card ' + s + ' square ' + i); });
}
for (let i = 0; i < 50; i++) {
  const seed = i.toString(16).padStart(8, '0').repeat(8), o = B.order(seed);
  assert.deepEqual([...o].sort((a, b) => a - b), Array.from({length: 75}, (_, k) => k + 1));
  for (const p of Object.keys(B.PATTERNS)) { const c = B.completes(B.card(i + 1), o, p); assert(c >= 4 && c <= 75); assert(B.winning(B.card(i + 1), o, p, c)); assert(!B.winning(B.card(i + 1), o, p, c - 1)); }
}

/* ---------- the hall, with a stand-in for Cloudflare's storage and WebSockets ---------- */
let NOW = B.startOf(1995520) + 600000;   // ten minutes into the 11 AM Eastern game on November 29, 2026
Date.now = () => NOW;
const RealResponse = globalThis.Response;
globalThis.Response = class extends RealResponse {
  constructor(b, init) {
    super(b, init && init.status === 101 ? Object.assign({}, init, {status: 200}) : init);
    if (init && init.webSocket) this.webSocket = init.webSocket;
  }
};
const sent = [];
function sock(name) {
  let att = null;
  return {name, closed: false, serializeAttachment(a) { att = JSON.parse(JSON.stringify(a)); }, deserializeAttachment() { return att; },
    send(m) { sent.push([name, JSON.parse(m)]); }, close() { this.closed = true; }};
}
let pairs = 0;
globalThis.WebSocketPair = class { constructor() { pairs++; return [sock('client' + pairs), sock('p' + pairs)]; } };
function storage() {
  const db = new DatabaseSync(':memory:'), kv = new Map();
  return {db, async get(k) { return kv.get(k); }, async put(k, v) { kv.set(k, v); },
    sql: {exec(q, ...args) {
      const st = db.prepare(q);
      let rows = [];
      if (st.columns().length) rows = st.all(...args); else st.run(...args);
      return {toArray: () => rows, one: () => rows[0], [Symbol.iterator]: () => rows[Symbol.iterator]()};
    }}};
}
const sockets = [];
const ctx = {storage: storage(), acceptWebSocket(ws) { sockets.push(ws); }, getWebSockets() { return sockets.filter(s => !s.closed); },
  blockConcurrencyWhile(fn) { return fn(); }};
const hall = new W.Hall(ctx, {SPONSOR: ''});
await hall.ready;
const secret = await ctx.storage.get('secret');
assert.match(secret, /^[0-9a-f]{64}$/, 'the hall makes its own secret');
const again = new W.Hall(ctx, {});
await again.ready;
assert.equal(await again.seed(5), await hall.seed(5), 'and keeps it');

const n = B.gameAt(NOW), g = n + 1;
const connect = async (dev, where) => {
  const r = await hall.fetch(new Request('https://hall/hall' + (dev ? '?d=' + dev : ''), {headers: {upgrade: 'websocket', 'x-hall-where': where || ''}}));
  assert(r.webSocket);
  const ws = sockets[sockets.length - 1];
  return {ws, hi: sent.filter(s => s[0] === ws.name).pop()[1]};
};
const msgs = (ws, t) => sent.filter(s => s[0] === ws.name && (!t || s[1].t === t)).map(s => s[1]);

// Coming in: the game, the next game's seal and the room.
const A = await connect('a'.repeat(16), 'OH');
assert.equal(A.hi.t, 'hi');
assert.equal(A.hi.you, 'OH');
assert.equal(A.hi.game.n, n);
assert.equal(A.hi.game.pattern, 'stamp');
assert.equal(A.hi.game.seed, await hall.seed(n), 'a started game shows its seed');
assert.equal(A.hi.next.n, g);
assert.equal(A.hi.next.seed, undefined, 'the next game\'s seed stays secret');
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, '0')).join('');
assert.equal(A.hi.next.seal, hex(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(await hall.seed(g)))), 'but its seal is shown');
assert.deepEqual([A.hi.online, A.hi.today, A.hi.states], [1, 1, ['OH']]);
const K = await connect('b'.repeat(16), 'KY');
assert.deepEqual([K.hi.online, K.hi.today], [2, 2]);
NOW += 2500;
const A2 = await connect('a'.repeat(16), 'OH');
assert.equal(A2.hi.today, 2, 'the same device counts once a day');
assert.deepEqual(A2.hi.states, ['KY', 'OH']);
const X = await connect('', '@CA');
assert.equal(X.hi.today, 2, 'no device id: not counted');
assert.equal(msgs(A.ws, 'room').length >= 1, true, 'the room hears when someone comes in');

// Dealing: only for the next game, before it starts, four cards at most per connection.
await hall.webSocketMessage(A.ws, JSON.stringify({t: 'deal', g: n, k: 2}));
assert.equal(msgs(A.ws, 'cards').pop().why, 'closed', 'no cards for a game already under way');
await hall.webSocketMessage(A.ws, JSON.stringify({t: 'deal', g, k: 3}));
const dealt = msgs(A.ws, 'cards').pop();
assert(dealt.ok);
assert.equal(dealt.cards.length, 3);
for (const c of dealt.cards) assert.equal(c.sig, await hall.cardSig(g, c.s));
await hall.webSocketMessage(A.ws, JSON.stringify({t: 'deal', g, k: 4}));
assert.equal(msgs(A.ws, 'cards').pop().cards.length, 1, 'a fourth card, and no more');
await hall.webSocketMessage(A.ws, JSON.stringify({t: 'deal', g, k: 1}));
assert.equal(msgs(A.ws, 'cards').pop().why, 'enough');
const http = await (await hall.fetch(new Request('https://hall/deal', {method: 'POST', body: JSON.stringify({g, k: 9})}))).json();
assert.equal(http.cards.length, 4, 'the fallback deals up to four');

// Hellos: set phrases only, not too often.
await hall.webSocketMessage(K.ws, JSON.stringify({t: 'hello', p: 1}));
assert.deepEqual(msgs(A.ws, 'hello').pop(), {t: 'hello', p: 1, st: 'KY', now: NOW});
const hellos = () => msgs(A.ws, 'hello').length;
await hall.webSocketMessage(K.ws, JSON.stringify({t: 'hello', p: 2}));
assert.equal(hellos(), 1, 'too soon after the last one');
NOW += 9000;
await hall.webSocketMessage(K.ws, JSON.stringify({t: 'hello', p: 99}));
await hall.webSocketMessage(K.ws, JSON.stringify({t: 'hello', p: 'hi <b>'}));
await hall.webSocketMessage(K.ws, 'not json');
assert.equal(hellos(), 1, 'nothing but a set phrase');

// The start: the seed is handed out and matches the seal.
NOW = B.startOf(g) + 100;
await hall.webSocketMessage(A.ws, JSON.stringify({t: 'game'}));
const live = msgs(A.ws, 'game').pop();
assert.equal(live.game.n, g);
assert.equal(hex(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(live.game.seed))), A.hi.next.seal, 'the seed matches the seal shown earlier');
const balls = B.order(live.game.seed), pat = B.patternOf(g);
assert.equal(pat, 'line');
// Find cards that finish on the same ball (a tie), one that finishes earlier and one that finishes later.
const done = s => B.completes(B.card(s), balls, pat);
const byBall = new Map();
for (let s = 1; s < 20000; s++) { const c = done(s); if (!byBall.has(c)) byBall.set(c, []); byBall.get(c).push(s); }
const W1 = [...byBall.keys()].filter(c => c >= 8 && byBall.get(c).length >= 2 && byBall.has(c + 1)).sort((a, b) => a - b)[0];
const [t1, t2] = byBall.get(W1), slow = byBall.get(W1 + 1)[0];
const claim = async (ws, s, sig) => { await hall.webSocketMessage(ws, JSON.stringify({t: 'claim', g, s, sig: sig || await hall.cardSig(g, s)})); return msgs(ws, 'claim').pop(); };

NOW = B.ballTime(g, W1 - 1) + 10;
assert.equal((await claim(A.ws, t1)).why, 'early', 'not a bingo yet');
NOW = B.ballTime(g, W1) + 10;
assert.equal((await claim(A.ws, t1, '0'.repeat(16))).why, 'card', 'a card the hall didn\'t deal');
assert.equal((await claim(A.ws, t1 + 0)).ok, true);
const heard = msgs(K.ws, 'bingo').pop();
assert.deepEqual([heard.w, heard.wins.length, heard.wins[0].st], [W1, 1, 'OH'], 'the room hears the bingo');
assert.equal(heard.closes, B.closesAt(g, W1));
NOW = B.ballTime(g, W1 + 1) + 10;
assert.equal((await claim(K.ws, slow)).why, 'beaten', 'a later bingo loses');
const tie = await claim(K.ws, t2);
assert.equal(tie.ok, true, 'a bingo on the same ball shares the win');
assert.deepEqual(tie.wins.map(w => w.st).sort(), ['KY', 'OH']);
NOW = B.closesAt(g, W1);
assert.equal((await claim(K.ws, t2)).why, 'over', 'the game closes three ball-gaps after the win');
assert.deepEqual(hall.winners().map(w => [w.g, w.c]), [[g, W1], [g, W1]], 'then it joins the winners');
assert.equal((await claim(K.ws, t1)).why, 'over');

// A sleeper: a card that finished more than two balls ago can't be called.
const g2 = g + 1;
NOW = B.startOf(g2) + 1000;
const o2 = B.order(await hall.seed(g2)), p2 = B.patternOf(g2);
let sleepy = 1; while (B.completes(B.card(sleepy), o2, p2) > 60) sleepy++;
const c2 = B.completes(B.card(sleepy), o2, p2);
NOW = B.ballTime(g2, c2 + 3) + 10;
const slept = await (await hall.fetch(new Request('https://hall/claim', {method: 'POST', headers: {'x-hall-where': 'TX'}, body: JSON.stringify({g: g2, s: sleepy, sig: await hall.cardSig(g2, sleepy)})}))).json();
assert.deepEqual([slept.ok, slept.why, slept.c], [false, 'late', c2]);
NOW = B.ballTime(g2, c2 + 2) + 10;
const woke = await (await hall.fetch(new Request('https://hall/claim', {method: 'POST', headers: {'x-hall-where': 'TX'}, body: JSON.stringify({g: g2, s: sleepy, sig: await hall.cardSig(g2, sleepy)})}))).json();
assert.equal(woke.ok, true, 'two balls late is still in time');
assert.equal(msgs(A.ws, 'bingo').pop().wins[0].st, 'TX');
assert.equal((await (await hall.fetch(new Request('https://hall/claim', {method: 'POST', body: '{"g":"x"}'}))).json()).why, 'bad');

// Old days and old bingos are cleared.
ctx.storage.sql.exec("INSERT INTO seen (day, dev, st) VALUES ('2020-01-01', 'old', 'OH')");
NOW += 3 * 86400000;
await connect('c'.repeat(16), 'OH');
assert.equal(ctx.storage.db.prepare("SELECT COUNT(*) AS n FROM seen WHERE day = '2020-01-01'").get().n, 0);
NOW += 8 * 86400000;
await connect('d'.repeat(16), 'OH');
assert.equal(ctx.storage.db.prepare('SELECT COUNT(*) AS n FROM claims').get().n, 0, 'bingos are kept seven days');

// Leaving.
const before = A.ws;
await hall.webSocketClose(before);
assert.equal(before.closed, true);

/* ---------- the Worker in front ---------- */
const stubbed = [];
const env = {HALL: {idFromName: name => name, get: () => ({fetch: req => { stubbed.push(req); return hall.fetch(req); }})}};
const FB = 'https://www.findbingo.org';
assert.equal(W.where({cf: {country: 'US', regionCode: 'OH'}}), 'OH');
assert.equal(W.where({cf: {country: 'CA', regionCode: 'ON'}}), '@CA');
assert.equal(W.where({cf: {country: 'T1'}}), '');
assert.equal(W.where({}), '');
let r = await W.default.fetch(new Request('https://bingo-hall.example/api/hall', {headers: {origin: 'https://evil.example', upgrade: 'websocket'}}), env);
assert.equal(r.status, 403, 'other sites can\'t open the hall');
r = await W.default.fetch(new Request('https://bingo-hall.example/api/hall', {headers: {origin: FB}}), env);
assert.equal(r.status, 426);
const req = new Request('https://bingo-hall.example/api/hall?d=' + 'e'.repeat(16), {headers: {origin: FB, upgrade: 'websocket'}});
Object.defineProperty(req, 'cf', {value: {country: 'US', regionCode: 'PA'}});
r = await W.default.fetch(req, env);
assert(r.webSocket);
assert.equal(stubbed.pop().headers.get('x-hall-where'), 'PA', 'the state comes from Cloudflare, not the page');
r = await W.default.fetch(new Request('https://bingo-hall.example/api/game', {headers: {origin: FB}}), env);
assert.equal(r.headers.get('access-control-allow-origin'), FB);
const gm = await r.json();
assert.equal(gm.game.n, B.gameAt(NOW));
assert.equal(typeof gm.online, 'number');
r = await W.default.fetch(new Request('https://bingo-hall.example/api/deal', {method: 'POST', headers: {origin: FB}, body: JSON.stringify({g: B.gameAt(NOW) + 1, k: 1})}), env);
assert.equal((await r.json()).cards.length, 1);
r = await W.default.fetch(new Request('https://bingo-hall.example/api', {headers: {origin: 'https://evil.example'}}), env);
assert.equal(r.headers.get('access-control-allow-origin'), null);
assert.equal((await r.json()).name, 'Find Bingo Live');
r = await W.default.fetch(new Request('https://bingo-hall.example/nope'), env);
assert.equal(r.status, 404);

globalThis.Response = RealResponse;
console.log('bingo hall ok');
