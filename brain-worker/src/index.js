// One brain for everyone: a Durable Object runs the page's own brain script all day with virtual time,
// and the page only checks in on it. Visitors' questions and teaching go into this one brain.
import boot from '../gen/brain.mjs';
import { makeWorld } from './harness.mjs';

const ORIGINS = /^(https:\/\/(www\.)?femishonuga\.com|http:\/\/(localhost|127\.0\.0\.1)(:\d+)?)$/;
const cors = o => ({ 'Access-Control-Allow-Origin': ORIGINS.test(o || '') ? o : 'https://femishonuga.com', 'Access-Control-Allow-Methods': 'GET, POST, OPTIONS', 'Access-Control-Allow-Headers': 'Content-Type', Vary: 'Origin' });
const b64 = f => { const u = new Uint8Array(f.buffer, f.byteOffset, f.byteLength); let s = ''; for (let i = 0; i < u.length; i += 8192) s += String.fromCharCode(...u.subarray(i, i + 8192)); return btoa(s); };
const MINUTE = 60e3;

export default {
  async fetch(req, env) {
    const o = req.headers.get('Origin'), h = cors(o);
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: h });
    const r = await env.BRAIN.get(env.BRAIN.idFromName('one')).fetch(req);
    const res = new Response(r.body, r); for (const [k, v] of Object.entries(h)) res.headers.set(k, v); return res;
  },
  // keeps the alarm chain alive if it ever breaks
  async scheduled(_, env) { await env.BRAIN.get(env.BRAIN.idFromName('one')).fetch('https://brain/wake'); },
};

export class Brain {
  constructor(state, env) { this.state = state; this.env = env; this.B = null; this.cache = null; this.hits = new Map(); this.savedP = 0; }

  async load() {
    if (this.B) return;
    const s = this.state.storage, m = await s.get(['key', 'M', 'steps', 'last', 'P0', 'P1', 'P2', 'P3', 'P4', 'P5']);
    const P = [0, 1, 2, 3, 4, 5].map(k => m.get('P' + k)).filter(Boolean);
    const restore = m.get('M') && P.length >= 5 ? { key: m.get('key'), M: m.get('M'), steps: m.get('steps'), P } : undefined;
    const now = Date.now();
    this.w = makeWorld({ now: Math.max(now - 2 * MINUTE, m.get('last') || now), fetch: (...a) => fetch(...a), restore });
    this.w.G.onerror = e => console.log('brain error', e?.stack || e);
    this.B = boot(this.w.G);
    // the page's data changed (new writing on the site): the word network starts over, as it does in a browser, but keeps what visitors taught
    if (restore && restore.key !== this.B.key) for (const t of restore.M.taught || []) this.B.act('teach', t);
  }

  async live() {
    await this.load();
    const now = Date.now();
    this.w.jump(now - 2 * MINUTE);
    this.w.advance(now - this.w.now);
    this.B.train(+this.env.STEPS || 300);
    await Promise.race([this.w.settle(), new Promise(r => setTimeout(r, 15e3))]);
    await this.save();
  }

  async save(force) {
    const S = this.B.snap(), put = { key: S.key, M: S.M, steps: S.steps, last: this.w.now };
    if (force || Date.now() - this.savedP > 10 * MINUTE) { S.P.forEach((p, k) => (put['P' + k] = p)); this.savedP = Date.now(); }
    await this.state.storage.put(put);
    this.cache = null;
  }

  async alarm() {
    const t0 = Date.now();
    try { await this.live(); console.log('thought cycle', this.B.snap().steps, 'steps', Date.now() - t0, 'ms'); } finally { await this.state.storage.setAlarm(Date.now() + MINUTE); }
  }

  async fetch(req) {
    const url = new URL(req.url), json = (o, status = 200, extra = {}) => new Response(JSON.stringify(o), { status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', ...extra } });
    await this.load();
    const a = await this.state.storage.getAlarm();
    if (!a || a < Date.now() - 2 * MINUTE) await this.state.storage.setAlarm(Date.now() + 1000); // none, or one that never fired
    if (url.pathname === '/wake') return json({ ok: true });
    if (req.method === 'GET' && url.pathname === '/state') {
      const S = this.B.snap();
      if (url.searchParams.has('lite')) return json({ steps: S.steps, M: S.M });
      if (!this.cache || Date.now() - this.cache.at > MINUTE) this.cache = { at: Date.now(), body: JSON.stringify({ key: S.key, value: JSON.stringify({ M: S.M, steps: S.steps, P: S.P.map(b64) }) }) };
      return new Response(this.cache.body, { headers: { 'Content-Type': 'application/json', 'Cache-Control': 'public, max-age=60' } });
    }
    if (req.method === 'POST' && url.pathname === '/event') {
      const ip = req.headers.get('CF-Connecting-IP') || 'local', now = Date.now(), h = (this.hits.get(ip) || []).filter(t => now - t < MINUTE);
      if (h.length >= 20) return json({ error: 'slow down' }, 429);
      h.push(now); this.hits.set(ip, h); if (this.hits.size > 5000) this.hits.clear();
      const raw = await req.text(); if (raw.length > 2000) return json({ error: 'too long' }, 413);
      let e; try { e = JSON.parse(raw); } catch { return json({ error: 'bad json' }, 400); }
      if (!['ask', 'teach', 'choose'].includes(e?.k) || (e.t != null && typeof e.t !== 'string')) return json({ error: 'bad event' }, 400);
      const said = this.B.act(e.k, e.t, e.k === 'choose' ? Number(e.i) : undefined);
      if (said === null) return json({ error: 'not kept' }, 422);
      this.cache = null;
      return json({ ok: true, said: said || undefined });
    }
    return json({ error: 'not found' }, 404);
  }
}
