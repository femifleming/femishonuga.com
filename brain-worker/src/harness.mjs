// A browser without a screen, so the page's own brain script can think on a server with virtual time.
const NUM = new Set(['width', 'height', 'scrollTop', 'scrollLeft', 'scrollHeight', 'clientWidth', 'clientHeight', 'offsetWidth', 'offsetHeight', 'length', 'currentTime', 'sampleRate', 'childElementCount']);
export function stub() {
  const t = function () {}; t.s = {};
  return new Proxy(t, {
    get(t, k) {
      if (k === Symbol.toPrimitive) return h => (h === 'number' ? 0 : '');
      if (k === Symbol.iterator) return function* () {};
      if (k === 'then' || typeof k === 'symbol') return undefined;
      if (k in t.s) return t.s[k];
      if (NUM.has(k)) return 0;
      if (k === 'measureText') return () => ({ width: 0 });
      if (k === 'getBoundingClientRect') return () => ({ x: 0, y: 0, width: 0, height: 0, left: 0, top: 0, right: 0, bottom: 0 });
      if (k === 'getAttribute') return () => null;
      return (t.s[k] = stub());
    },
    set(t, k, v) { t.s[k] = v; return true; },
    apply() { return stub(); },
    construct() { return stub(); },
  });
}

// shortcut: regex parsing, good enough for the site's own plain pages; upgrade to HTMLRewriter if sync starts missing text
const text = s => s.replace(/<[^>]+>/g, '').replace(/&nbsp;/g, ' ').replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&amp;/g, '&');
export class DOMParser {
  parseFromString(h) {
    let html = String(h);
    return {
      get title() { return text((html.match(/<title[^>]*>([\s\S]*?)<\/title>/i) || ['', ''])[1]).trim(); },
      querySelectorAll(sel) {
        if (sel === 'a[href]') return [...html.matchAll(/<a\b[^>]*?\bhref\s*=\s*["']([^"']*)["']/gi)].map(m => ({ getAttribute: () => m[1] }));
        if (sel === 'script,style,nav') return [{ remove() { html = html.replace(/<(script|style|nav)\b[\s\S]*?<\/\1\s*>/gi, ''); } }];
        if (sel === 'p,li,pre') return [...html.matchAll(/<(p|li|pre)\b[^>]*>([\s\S]*?)<\/\1\s*>/gi)].map(m => ({ textContent: text(m[2]) }));
        return [];
      },
    };
  }
}

export function makeWorld({ now = Date.now(), fetch: f, restore } = {}) {
  let clock = now, nextId = 1;
  const timers = new Map(), pending = new Set();
  const RealDate = Date;
  class VDate extends RealDate { constructor(...a) { a.length ? super(...a) : super(clock); } static now() { return clock; } }
  const add = (fn, ms, every) => { const id = nextId++; ms = Math.max(0, +ms || 0); timers.set(id, { fn, at: clock + ms, every: every ? Math.max(ms, 50) : 0 }); return id; };
  const store = new Map();
  const doc = stub();
  doc.hidden = false; doc.visibilityState = 'visible';
  doc.querySelectorAll = () => []; doc.querySelector = () => stub();
  const G = {
    Date: VDate,
    performance: { now: () => clock - now },
    setTimeout: (fn, ms) => add(fn, ms, false), setInterval: (fn, ms) => add(fn, ms, true),
    clearTimeout: id => timers.delete(id), clearInterval: id => timers.delete(id),
    requestAnimationFrame: () => 0, cancelAnimationFrame: () => {},
    addEventListener: () => {}, removeEventListener: () => {},
    document: doc, navigator: { userAgent: 'brain', language: 'en' },
    location: new URL('https://femishonuga.com/femi-brain-3d.html'),
    localStorage: { getItem: k => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)), removeItem: k => store.delete(k), key: i => [...store.keys()][i] ?? null, get length() { return store.size; }, clear: () => store.clear() },
    innerWidth: 1280, innerHeight: 800, devicePixelRatio: 1,
    getComputedStyle: () => ({ getPropertyValue: () => '' }), matchMedia: () => ({ matches: false, addEventListener() {} }),
    Audio: stub(), SpeechSynthesisUtterance: stub(), Option: stub(),
    DOMParser, HEADLESS: true, PAUSE: true, RESTORE: restore,
    fetch: (...a) => { const p = Promise.resolve().then(() => f(...a)); pending.add(p); p.finally(() => pending.delete(p)).catch(() => {}); return p; },
  };
  G.window = G; G.self = G;
  return {
    G,
    get now() { return clock; },
    // run every timer due up to clock+ms, in order; an interval that falls far behind runs once, not hundreds of times
    advance(ms) {
      const end = clock + ms;
      for (;;) {
        let best = null;
        for (const [id, t] of timers) if (t.at <= end && (!best || t.at < best[1].at)) best = [id, t];
        if (!best) break;
        const [id, t] = best;
        clock = Math.max(clock, t.at);
        if (t.every) t.at = Math.max(t.at + t.every, clock + t.every * (t.every < 1000 ? 20 : 1)); else timers.delete(id);
        try { t.fn(); } catch (e) { G.onerror?.(e); }
      }
      clock = end;
    },
    // after a long gap (the server was away) time jumps, and each timer runs once instead of catching up on every missed turn
    jump(to) { if (to <= clock) return; clock = to; for (const t of timers.values()) if (t.at < clock) t.at = clock; },
    settle: () => Promise.allSettled([...pending]),
  };
}
