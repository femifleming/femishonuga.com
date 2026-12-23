// Minimal weather effects that follow the real weather. Add class="snowy" to any box to give it a snow cap.
(() => {
  // Set to null to use the visitor's location instead (the browser asks permission).
  // West longitudes and south latitudes are negative.
  const PLACE = { lat: 40.7128, lon: -74.0060 };   // New York City
  // To preview, add ?weather= plus snow, rain, drizzle or wind to your page's address.
  const preview = new URLSearchParams(location.search).get('weather');
  let mode = null;   // one of the names above, or null (nothing)

  function start_snow() {
  const canvas = document.createElement('canvas');
  canvas.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;pointer-events:none;z-index:2147483647;filter:drop-shadow(0 0 1px rgba(0,0,0,.6))';
  document.body.appendChild(canvas);
  const ctx = canvas.getContext('2d');
  const rand = (a, b) => a + Math.random() * (b - a);
  let W, H, flakes = [];

  function makeFlake(y) {
    const r = rand(0.7, 2.1);
    return {
      x: rand(0, W), y, r,
      vy: rand(8, 20),               // fall speed, pixels per second
      sway: rand(1, 6), phase: rand(0, 7),
      alpha: rand(0.35, 0.85),
      // uneven corners, so flakes look like flecks rather than perfect dots
      shape: Array.from({ length: 6 }, (_, i) => {
        const a = i / 6 * Math.PI * 2, d = r * rand(0.6, 1.4);
        return [Math.cos(a) * d, Math.sin(a) * d];
      })
    };
  }

  function resize() {
    const dpr = window.devicePixelRatio || 1;
    W = innerWidth; H = innerHeight;
    canvas.width = W * dpr; canvas.height = H * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    const count = Math.round(W * H / ({ rain: 3500, drizzle: 4500, wind: 14000 }[mode] || 8500));   // bigger number = less
    flakes = Array.from({ length: count }, () => makeFlake(rand(0, H)));
  }

  // Snow caps
  const caps = [...document.querySelectorAll('.snowy')].map(el => {
    const c = document.createElement('canvas');
    c.style.cssText = 'position:absolute;pointer-events:none;z-index:2147483646';
    document.body.appendChild(c);
    return { el, c, seed: rand(0, 100) };
  });

  function drawCap({ el, c, seed }, age) {
    const box = el.getBoundingClientRect();
    const w = Math.round(box.width), h = 30, dpr = window.devicePixelRatio || 1;
    c.style.left = box.left + scrollX + 'px';
    c.style.top = box.top + scrollY - 14 + 'px';
    c.style.width = w + 'px'; c.style.height = h + 'px';
    c.width = w * dpr; c.height = h * dpr;
    const g = c.getContext('2d');
    g.scale(dpr, dpr);

    const depth = 9 + 6 * Math.min(age / 30, 1);   // piles up over 30 seconds
    const base = 22;                              // 8px below the box's top edge
    const wave = x => Math.sin(x / 47 + seed) + Math.sin(x / 19 + seed * 2) * 0.5;
    g.beginPath();
    g.moveTo(0, base);
    g.quadraticCurveTo(0, base - depth, 18, base - depth);
    for (let x = 18; x <= w - 18; x += 6) g.lineTo(x, base - depth + wave(x));
    g.quadraticCurveTo(w, base - depth, w, base);
    for (let x = w; x >= 0; x -= 6) g.lineTo(x, base + wave(x + 90) * 1.2);
    g.closePath();
    g.fillStyle = '#e6e6e2';
    g.fill();

    // grainy texture
    g.clip();
    g.fillStyle = 'rgba(120,120,115,.25)';
    for (let i = 0; i < w * 1.5; i++) {
      g.fillRect((i * 37.7 + seed * 13) % w, (i * 7.31) % h, 0.8, 0.8);
    }
  }

  const makeLeaf = x => ({
    x, y: rand(0, H), size: rand(6, 11), speed: rand(90, 200),
    spin: rand(1, 3), phase: rand(0, 7),
    color: ['#b5763c', '#9c5a35', '#a8924a'][Math.floor(rand(0, 3))]
  });
  let leaves = [], lifted = [];

  // On windy days, lift images above the effect so it passes behind them
  function layer() {
    lifted.forEach(([img, css]) => img.style.cssText = css);
    lifted = [];
    canvas.style.zIndex = mode === 'wind' ? 2147483000 : 2147483647;
    if (mode !== 'wind') return;
    leaves = Array.from({ length: 14 }, () => makeLeaf(rand(0, W)));
    document.querySelectorAll('img, picture, video').forEach(img => {
      lifted.push([img, img.style.cssText]);
      if (getComputedStyle(img).position === 'static') img.style.position = 'relative';
      img.style.zIndex = 2147483001;
    });
  }

  let last = 0, start = null, capTimer = -1;
  function frame(now) {
    start ??= now;
    const dt = Math.min((now - (last || now)) / 1000, 0.05);
    last = now;
    const t = now / 1000;
    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = '#d8d8d4';

    if (mode === 'rain' || mode === 'drizzle') {
      const light = mode === 'drizzle';
      ctx.strokeStyle = '#9fb4cc';
      ctx.lineWidth = 1;
      for (const f of flakes) {
        const speed = f.vy * (light ? 18 : 45);
        f.y += speed * dt; f.x -= speed * 0.12 * dt;
        if (f.y > H + 20) Object.assign(f, makeFlake(-20), { x: rand(0, W * 1.15) });
        ctx.globalAlpha = f.alpha * 0.45;   // rain brightness: lower is fainter
        ctx.beginPath();
        ctx.moveTo(f.x, f.y);
        ctx.lineTo(f.x + f.r * (light ? 0.4 : 1.2), f.y - f.r * (light ? 3 : 10));
        ctx.stroke();
      }
    }

    if (mode === 'wind') {
      ctx.strokeStyle = '#b8bcc0';
      ctx.lineWidth = 1;
      for (const f of flakes) {
        f.x += f.vy * 18 * dt;
        if (f.x > W + 60) Object.assign(f, makeFlake(rand(0, H)), { x: -60 });
        const y = f.y + Math.sin(t + f.phase) * f.sway * 2;
        ctx.globalAlpha = f.alpha * 0.45;
        ctx.beginPath();
        ctx.moveTo(f.x, y);
        ctx.lineTo(f.x - f.r * 25, y);
        ctx.stroke();
      }
    }

    if (mode === 'wind') {
      for (const leaf of leaves) {
        leaf.x += leaf.speed * dt;
        if (leaf.x > W + 40) Object.assign(leaf, makeLeaf(-40));
        const y = leaf.y + Math.sin(t * 1.5 + leaf.phase) * 35;
        const a = t * leaf.spin + leaf.phase, z = leaf.size;
        ctx.save();
        ctx.translate(leaf.x, y);
        ctx.rotate(a);
        ctx.scale(1, 0.35 + 0.65 * Math.abs(Math.cos(a * 0.7)));   // flutter
        ctx.globalAlpha = 0.8;
        ctx.fillStyle = leaf.color;
        ctx.beginPath();
        ctx.moveTo(-z, 0);
        ctx.quadraticCurveTo(0, -z * 0.8, z, 0);
        ctx.quadraticCurveTo(0, z * 0.8, -z, 0);
        ctx.fill();
        ctx.restore();
      }
    }

    for (const f of mode === 'snow' ? flakes : []) {
      f.y += f.vy * dt;
      if (f.y > H + 5) Object.assign(f, makeFlake(-5));
      const x = f.x + Math.sin(t * 0.5 + f.phase) * f.sway;
      ctx.globalAlpha = f.alpha * (1 - 0.5 * f.y / H);   // dimmer lower down
      ctx.beginPath();
      f.shape.forEach(([px, py], i) => ctx[i ? 'lineTo' : 'moveTo'](x + px, f.y + py));
      ctx.fill();
    }

    if (mode === 'snow' && t - capTimer > 0.5) {
      capTimer = t;
      caps.forEach(cap => drawCap(cap, (now - start) / 1000));
    }
    requestAnimationFrame(frame);
  }

  function setMode(next) {
    if (next === mode) return;
    mode = next;
    start = null; capTimer = -1;
    canvas.style.display = mode ? '' : 'none';
    canvas.style.filter = mode === 'snow' ? 'drop-shadow(0 0 1px rgba(0,0,0,.6))' : 'none';
    caps.forEach(cap => cap.c.style.display = mode === 'snow' ? '' : 'none');
    resize();
    layer();
  }

  // Weather comes from Open-Meteo (free for non-commercial use, no key needed)
  async function check(lat, lon) {
    try {
      const res = await fetch(`https://api.open-meteo.com/v1/forecast?latitude=${lat}&longitude=${lon}&current=weather_code,wind_speed_10m`);
      const { weather_code: code, wind_speed_10m: wind } = (await res.json()).current;
      // wind is in km/h
      if ((code >= 71 && code <= 77) || code === 85 || code === 86) setMode('snow');
      else if ((code >= 61 && code <= 67) || (code >= 80 && code <= 82) || code >= 95) setMode('rain');
      else if (code >= 51 && code <= 57) setMode('drizzle');
      else if (wind >= 30) setMode('wind');
      else setMode(null);
    } catch (err) {
      console.warn('Weather check failed:', err);
    }
  }

  function watch(lat, lon) {
    check(lat, lon);
    setInterval(() => check(lat, lon), 10 * 60 * 1000);
  }

  addEventListener('resize', resize);
  canvas.style.display = 'none';
  caps.forEach(cap => cap.c.style.display = 'none');
  resize();
  requestAnimationFrame(frame);

  if (preview) setMode(preview);
  else if (PLACE) watch(PLACE.lat, PLACE.lon);
  else navigator.geolocation?.getCurrentPosition(
    pos => watch(pos.coords.latitude.toFixed(2), pos.coords.longitude.toFixed(2)),
    err => console.warn('No location:', err.message));
  }

  // wait for the page if the script was placed in <head>
  if (document.body) start_snow();
  else addEventListener('DOMContentLoaded', start_snow);
})();
