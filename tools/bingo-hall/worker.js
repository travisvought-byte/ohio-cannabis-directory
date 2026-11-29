/* Find Bingo Live: the bingo-hall server (a Cloudflare Worker with one Durable Object, the hall).
   A free game of bingo every 15 minutes that everyone on findbingo.org plays together. No accounts, no prizes.
   - GET  /api/game   the game now and the next one: start, pattern, the ball seed once a game has started, its
                       bingos, a sealed hash of the next game's seed, recent winners and who's here today.
   - GET  /api/hall   a WebSocket: deal cards for the next game, get the seed at the start, call bingo, say hello
                       with a set phrase, and hear the room (players on now, players and states today, bingos).
   - POST /api/deal   cards for the next game, when a WebSocket can't connect. Body: {g, k}.
   - POST /api/claim  call bingo, when a WebSocket can't connect. Body: {g, s, sig}.
   Fair play: the hall makes its own secret on first use and keeps it in its storage. Each game's balls come from
   HMAC(secret, game number), handed out only once the game starts, and a hash of it is shown beforehand so anyone can
   check it wasn't changed. Cards are dealt (and signed) only before a game starts, so knowing the balls doesn't help.
   Kept: per day, a hash of each device's random id and its state (from Cloudflare's location of the connection), for
   "players today" and "states today", cleared after two days; and bingos (game, card, ball, state) for seven days. */
import * as B from './core.js';

const DAY = 86400000;
const ORIGINS = 'https://findbingo.org,https://www.findbingo.org,https://ohiobingo.org,https://www.ohiobingo.org,https://yogamomtalk.com,https://www.yogamomtalk.com,https://guide.vethomeguard.org';

function origins(env) { return String(env.ORIGINS || ORIGINS).split(',').map(s => s.trim()).filter(Boolean); }
function cors(req, env) {
  const o = req.headers.get('origin') || '';
  return origins(env).includes(o)
    ? {'access-control-allow-origin': o, 'vary': 'origin', 'access-control-allow-headers': 'content-type', 'access-control-allow-methods': 'GET, POST, OPTIONS', 'access-control-max-age': '86400'}
    : {'vary': 'origin'};
}
function json(data, status, extra) {
  return new Response(JSON.stringify(data), {status: status || 200, headers: Object.assign({'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store'}, extra || {})});
}
function hex(buf) { return [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, '0')).join(''); }
async function sha(s) { return hex(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s))); }
function randHex(n) { const a = new Uint8Array(n); crypto.getRandomValues(a); return hex(a); }
const ETDAY = new Intl.DateTimeFormat('en-CA', {timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit'});
export function etDay(t) { return ETDAY.format(new Date(t)); }
// Where a connection is from, as Cloudflare places it: a US state ("OH") or, outside the US, "@" and a country ("@CA").
export function where(req) {
  const cf = req.cf || {};
  if (cf.country === 'US' && /^[A-Z]{2}$/.test(cf.regionCode || '')) return cf.regionCode;
  if (/^[A-Z]{2}$/.test(cf.country || '') && cf.country !== 'US' && cf.country !== 'XX' && cf.country !== 'T1') return '@' + cf.country;
  return '';
}
function place(v) { return /^(@?[A-Z]{2})$/.test(v || '') ? v : ''; }
async function body(req) { try { const t = await req.text(); return t.length > 2000 ? {} : JSON.parse(t); } catch (e) { return {}; } }

export class Hall {
  constructor(ctx, env) {
    this.ctx = ctx; this.env = env;
    this.lastRoom = 0; this.lastHello = 0; this.cache = null; this.purged = '';
    this.ready = ctx.blockConcurrencyWhile(async () => {
      const sql = ctx.storage.sql;
      sql.exec('CREATE TABLE IF NOT EXISTS seen (day TEXT NOT NULL, dev TEXT NOT NULL, st TEXT NOT NULL, PRIMARY KEY (day, dev))');
      sql.exec('CREATE TABLE IF NOT EXISTS claims (g INTEGER NOT NULL, s INTEGER NOT NULL, c INTEGER NOT NULL, st TEXT NOT NULL, at INTEGER NOT NULL, PRIMARY KEY (g, s))');
      let secret = await ctx.storage.get('secret');
      if (!secret) { secret = randHex(32); await ctx.storage.put('secret', secret); }
      this.key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret), {name: 'HMAC', hash: 'SHA-256'}, false, ['sign']);
    });
    // A plain "ping" gets "pong" without waking the hall, so idle phones can keep their connection alive for free.
    if (typeof WebSocketRequestResponsePair === 'function' && ctx.setWebSocketAutoResponse) ctx.setWebSocketAutoResponse(new WebSocketRequestResponsePair('ping', 'pong'));
  }
  async sign(msg) { return hex(await crypto.subtle.sign('HMAC', this.key, new TextEncoder().encode(msg))); }
  seed(g) { return this.sign('bingo-hall:' + g); }
  async cardSig(g, s) { return (await this.sign('card:' + g + ':' + s)).slice(0, 16); }

  /* ---------- the room ---------- */
  async seen(dev, st, now) {
    const day = etDay(now), sql = this.ctx.storage.sql;
    sql.exec('INSERT OR IGNORE INTO seen (day, dev, st) VALUES (?, ?, ?)', day, (await sha('bingo-dev:' + day + ':' + dev)).slice(0, 20), st);
    if (this.purged !== day) {
      this.purged = day;
      sql.exec('DELETE FROM seen WHERE day < ?', etDay(now - 2 * DAY));
      sql.exec('DELETE FROM claims WHERE at < ?', now - 7 * DAY);
    }
    this.cache = null;
  }
  room(now) {
    if (!this.cache || now - this.cache.at > 30000) {
      const rows = this.ctx.storage.sql.exec('SELECT st, COUNT(*) AS n FROM seen WHERE day = ? GROUP BY st ORDER BY n DESC, st', etDay(now)).toArray();
      this.cache = {at: now, today: rows.reduce((a, r) => a + r.n, 0), states: rows.map(r => r.st).filter(Boolean).slice(0, 80)};
    }
    return {online: this.ctx.getWebSockets().length, today: this.cache.today, states: this.cache.states};
  }
  cast(msg, skip) {
    const text = JSON.stringify(msg);
    for (const s of this.ctx.getWebSockets()) { if (s !== skip) { try { s.send(text); } catch (e) { /* gone */ } } }
  }
  castRoom(now, skip) {
    if (now - this.lastRoom < 2000) return;
    this.lastRoom = now;
    this.cast(Object.assign({t: 'room', now}, this.room(now)), skip);
  }

  /* ---------- the games ---------- */
  bingos(g) {
    const rows = this.ctx.storage.sql.exec('SELECT s, c, st FROM claims WHERE g = ? ORDER BY at', g).toArray();
    const w = rows.length ? Math.min(...rows.map(r => r.c)) : null;
    return {w, wins: rows.filter(r => r.c === w).map(r => ({s: r.s, st: r.st}))};
  }
  winners() {
    const rows = this.ctx.storage.sql.exec('SELECT g, s, c, st FROM claims WHERE c = (SELECT MIN(c) FROM claims AS k WHERE k.g = claims.g) ORDER BY g DESC, at LIMIT 12').toArray();
    const now = Date.now();
    return rows.filter(r => B.closesAt(r.g, r.c) <= now).map(r => ({g: r.g, s: r.s, st: r.st, c: r.c}));
  }
  async game(now) {
    const n = B.gameAt(now), cur = {n, start: B.startOf(n), pattern: B.patternOf(n), seed: await this.seed(n)};
    Object.assign(cur, this.bingos(n));
    cur.closes = B.closesAt(n, cur.w);
    const next = {n: n + 1, start: B.startOf(n + 1), pattern: B.patternOf(n + 1), seal: await sha(await this.seed(n + 1))};
    const sponsor = String(this.env.SPONSOR || '').slice(0, 120);
    return {t: 'game', now, game: cur, next, sponsor, winners: this.winners()};
  }
  async deal(g, k, now) {
    const n = B.gameAt(now);
    if (g !== n + 1) return {t: 'cards', ok: false, g, why: 'closed', now};   // only for the next game, before it starts
    const cards = [];
    for (let i = 0; i < Math.max(1, Math.min(B.MAX_CARDS, k | 0)); i++) {
      const a = new Uint32Array(1); crypto.getRandomValues(a);
      const s = 1 + a[0] % 999999;
      cards.push({s, sig: await this.cardSig(g, s)});
    }
    return {t: 'cards', ok: true, g, cards, now};
  }
  async claim(m, st, now) {
    const g = m.g, s = m.s, n = B.gameAt(now);
    if (!Number.isInteger(g) || !Number.isInteger(s) || s < 1 || s > 999999 || typeof m.sig !== 'string') return {t: 'claim', ok: false, why: 'bad', now};
    if (g !== n) return {t: 'claim', ok: false, g, s, why: 'over', now};
    if (m.sig !== await this.cardSig(g, s)) return {t: 'claim', ok: false, g, s, why: 'card', now};
    const before = this.bingos(g);
    if (now >= B.closesAt(g, before.w)) return {t: 'claim', ok: false, g, s, why: 'over', now};
    const cur = B.called(g, now), c = B.completes(B.card(s), B.order(await this.seed(g)), B.patternOf(g));
    if (c > cur) return {t: 'claim', ok: false, g, s, why: 'early', now};
    if (cur - c > B.GRACE) return {t: 'claim', ok: false, g, s, c, why: 'late', now};
    if (before.w !== null && c > before.w) return {t: 'claim', ok: false, g, s, c, w: before.w, why: 'beaten', now};
    this.ctx.storage.sql.exec('INSERT OR IGNORE INTO claims (g, s, c, st, at) VALUES (?, ?, ?, ?, ?)', g, s, c, place(st), now);
    const after = this.bingos(g);
    return {t: 'claim', ok: true, g, s, c, w: after.w, wins: after.wins, closes: B.closesAt(g, after.w), now};
  }

  /* ---------- requests from the Worker ---------- */
  async fetch(req) {
    await this.ready;
    const url = new URL(req.url), now = Date.now(), st = place(req.headers.get('x-hall-where'));
    if (url.pathname === '/hall') {
      if (req.headers.get('upgrade') !== 'websocket') return new Response('websocket only', {status: 426});
      const pair = new WebSocketPair();
      this.ctx.acceptWebSocket(pair[1]);
      pair[1].serializeAttachment({st, g: 0, k: 0, h: 0});
      const dev = url.searchParams.get('d') || '';
      if (/^[a-f0-9]{16,32}$/.test(dev)) await this.seen(dev, st, now);
      pair[1].send(JSON.stringify(Object.assign(await this.game(now), {t: 'hi', you: st}, this.room(now))));
      this.castRoom(now, pair[1]);
      return new Response(null, {status: 101, webSocket: pair[0]});
    }
    if (url.pathname === '/game') return json(Object.assign(await this.game(now), this.room(now)));
    if (url.pathname === '/deal') { const m = await body(req); return json(await this.deal(m.g, m.k, now)); }
    if (url.pathname === '/claim') {
      const out = await this.claim(await body(req), st, now);
      if (out.ok) this.cast({t: 'bingo', g: out.g, w: out.w, wins: out.wins, closes: out.closes, now});
      return json(out);
    }
    return new Response('not here', {status: 404});
  }

  /* ---------- the WebSocket ---------- */
  async webSocketMessage(ws, msg) {
    await this.ready;
    let m;
    try { m = JSON.parse(typeof msg === 'string' ? msg : new TextDecoder().decode(msg)); } catch (e) { return; }
    if (!m || typeof m !== 'object') return;
    const a = ws.deserializeAttachment() || {}, now = Date.now(), send = o => { try { ws.send(JSON.stringify(o)); } catch (e) { /* gone */ } };
    if (m.t === 'game') return send(Object.assign(await this.game(now), this.room(now)));
    if (m.t === 'deal') {
      // Up to four cards per connection per game, like buying cards at a hall.
      if (a.g !== m.g) { a.g = m.g; a.k = 0; }
      const k = Math.min(B.MAX_CARDS - a.k, m.k | 0);
      if (k < 1) return send({t: 'cards', ok: false, g: m.g, why: 'enough', now});
      const out = await this.deal(m.g, k, now);
      if (out.ok) { a.k += out.cards.length; ws.serializeAttachment(a); }
      return send(out);
    }
    if (m.t === 'claim') {
      const out = await this.claim(m, a.st, now);
      send(out);
      if (out.ok) this.cast({t: 'bingo', g: out.g, w: out.w, wins: out.wins, closes: out.closes, now}, ws);
      return;
    }
    if (m.t === 'hello') {
      // Set phrases only, one every 8 seconds per player, and the wall moves at most once a second.
      const p = m.p;
      if (!Number.isInteger(p) || p < 0 || p >= B.PHRASES || now - (a.h || 0) < 8000 || now - this.lastHello < 1000) return;
      a.h = now; this.lastHello = now; ws.serializeAttachment(a);
      return this.cast({t: 'hello', p, st: a.st || '', now});
    }
  }
  async webSocketClose(ws) { try { ws.close(); } catch (e) { /* closed */ } this.castRoom(Date.now()); }
  async webSocketError(ws) { try { ws.close(); } catch (e) { /* closed */ } }
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url), p = url.pathname;
    if (req.method === 'OPTIONS') return new Response(null, {status: 204, headers: cors(req, env)});
    const hall = (path, init) => env.HALL.get(env.HALL.idFromName('hall')).fetch(new Request('https://hall' + path, init));
    try {
      if (p === '/api/hall') {
        if (!origins(env).includes(req.headers.get('origin') || '')) return new Response('no', {status: 403});
        if (req.headers.get('upgrade') !== 'websocket') return new Response('websocket only', {status: 426});
        const h = new Headers(req.headers); h.set('x-hall-where', where(req));
        return hall('/hall' + url.search, {headers: h});
      }
      let r = null;
      if (p === '/api/game' && req.method === 'GET') r = await hall('/game');
      else if ((p === '/api/deal' || p === '/api/claim') && req.method === 'POST') {
        r = await hall(p.slice(4), {method: 'POST', headers: {'content-type': 'application/json', 'x-hall-where': where(req)}, body: (await req.text()).slice(0, 2000)});
      }
      if (r) return new Response(r.body, {status: r.status, headers: Object.assign({'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store'}, cors(req, env))});
      if (p === '/' || p === '/api') return json({ok: true, name: 'Find Bingo Live', now: Date.now(), game: B.gameAt(Date.now())}, 200, cors(req, env));
      return json({ok: false, error: 'Not here.'}, 404, cors(req, env));
    } catch (e) {
      return json({ok: false, error: 'Something went wrong.'}, 500, cors(req, env));
    }
  }
};
