/* Find Bingo Live: the shared rules. The same code runs in the browser (findbingo.org/play/) and in this server, so a
   card or a ball order comes out the same on both. The golden values in tests/bingo-hall-worker.mjs here and in
   vhg-veteran-resident-guide's tests/findbingo.cjs must match: change both or neither. */
export const SLOT = 900000;   // a game every 15 minutes: :00, :15, :30 and :45
export const LEAD = 5000;     // "eyes down": the first ball comes 5 seconds after the start
export const EVERY = 7000;    // then a ball every 7 seconds
export const BALLS = 75;
export const GRACE = 2;       // a bingo can be called on its own ball or during the next two
export const MAX_CARDS = 4;
export const PHRASES = 8;     // the hello wall's set phrases; their words live in the page

export function letter(n) { return 'BINGO'[Math.floor((n - 1) / 15)]; }

// Two small seeded random number makers: mulberry32 deals cards, sfc32 mixes the balls.
export function mulberry32(a) {
  return function () {
    a |= 0; a = a + 0x6D2B79F5 | 0;
    let t = Math.imul(a ^ a >>> 15, 1 | a);
    t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t;
    return ((t ^ t >>> 14) >>> 0) / 4294967296;
  };
}
export function sfc32(a, b, c, d) {
  return function () {
    a >>>= 0; b >>>= 0; c >>>= 0; d >>>= 0;
    let t = (a + b) | 0;
    a = b ^ b >>> 9;
    b = c + (c << 3) | 0;
    c = (c << 21 | c >>> 11);
    d = d + 1 | 0;
    t = t + d | 0;
    c = c + t | 0;
    return (t >>> 0) / 4294967296;
  };
}

// A card from its serial number (1 to 999999): 25 squares row by row, with 0 for the free space in the middle.
// B is 1-15, I 16-30, N 31-45, G 46-60 and O 61-75, like a paper card.
export function card(serial) {
  const r = mulberry32(Math.imul(serial, 0x9E3779B1) ^ 0x5BD1E995), cols = [];
  for (let c = 0; c < 5; c++) {
    const pool = [];
    for (let i = 1; i <= 15; i++) pool.push(c * 15 + i);
    for (let i = 0; i < 5; i++) { const j = i + Math.floor(r() * (15 - i)), t = pool[i]; pool[i] = pool[j]; pool[j] = t; }
    cols.push(pool.slice(0, 5));
  }
  const out = [];
  for (let row = 0; row < 5; row++) for (let c = 0; c < 5; c++) out.push(row === 2 && c === 2 ? 0 : cols[c][row]);
  return out;
}

// The order the 75 balls come out in, from a game's seed (64 hex digits; the first 32 are used).
export function order(seed) {
  const w = [0, 8, 16, 24].map(i => parseInt(seed.slice(i, i + 8), 16) >>> 0);
  const r = sfc32(w[0], w[1], w[2], w[3]);
  for (let i = 0; i < 12; i++) r();
  const b = [];
  for (let i = 1; i <= BALLS; i++) b.push(i);
  for (let i = BALLS - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)), t = b[i]; b[i] = b[j]; b[j] = t; }
  return b;
}

// The patterns. Squares are numbered 0 to 24, row by row; 12 is the free space.
const LINES = [];
for (let i = 0; i < 5; i++) LINES.push([0, 1, 2, 3, 4].map(c => i * 5 + c));
for (let i = 0; i < 5; i++) LINES.push([0, 1, 2, 3, 4].map(r => r * 5 + i));
LINES.push([0, 6, 12, 18, 24], [4, 8, 12, 16, 20]);
export const PATTERNS = {
  line: {name: 'Any line', need: 1, masks: LINES},
  stamp: {name: 'Postage stamp', need: 1, masks: [[0, 1, 5, 6], [3, 4, 8, 9], [15, 16, 20, 21], [18, 19, 23, 24]]},
  corners: {name: 'Four corners', need: 1, masks: [[0, 4, 20, 24]]},
  two: {name: 'Two lines', need: 2, masks: LINES}
};
// Featured games, in Eastern time: 11 AM, 3 PM and 7 PM. Every other game is any line.
const FEATURED = {11: 'stamp', 15: 'corners', 19: 'two'};
const ET = new Intl.DateTimeFormat('en-US', {timeZone: 'America/New_York', hour: 'numeric', minute: 'numeric', hourCycle: 'h23'});
export function patternOf(n) {
  const parts = ET.formatToParts(new Date(n * SLOT));
  const h = +parts.find(p => p.type === 'hour').value % 24, m = +parts.find(p => p.type === 'minute').value;
  return m === 0 && FEATURED[h] ? FEATURED[h] : 'line';
}

// The ball count (1 to 75) at which a card has the pattern.
export function completes(nums, balls, pattern) {
  const pos = new Array(BALLS + 1).fill(BALLS + 1), p = PATTERNS[pattern];
  balls.forEach((n, i) => { pos[n] = i + 1; });
  const when = p.masks.map(m => Math.max(...m.map(i => nums[i] ? pos[nums[i]] : 0))).sort((a, b) => a - b);
  return when[p.need - 1];
}
// The squares that make the pattern once `count` balls are out, or null.
export function winning(nums, balls, pattern, count) {
  const out = new Set(balls.slice(0, count)), p = PATTERNS[pattern], done = p.masks.filter(m => m.every(i => !nums[i] || out.has(nums[i])));
  if (done.length < p.need) return null;
  return [...new Set(done.slice(0, p.need).flat())];
}

// The clock. Game n starts at n * 15 minutes since 1970 (UTC), so every device and the server agree.
export function gameAt(t) { return Math.floor(t / SLOT); }
export function startOf(n) { return n * SLOT; }
export function ballTime(n, k) { return n * SLOT + LEAD + (k - 1) * EVERY; }
export function called(n, t) { const s = t - n * SLOT - LEAD; return s < 0 ? 0 : Math.min(BALLS, Math.floor(s / EVERY) + 1); }
// When game n is over: one ball gap after the second ball past the winning ball (time for bingos on the same
// ball to be called), or after ball 75 when nobody has called one.
export function closesAt(n, win) { return ballTime(n, win ? Math.min(BALLS, win + GRACE) : BALLS) + EVERY; }
