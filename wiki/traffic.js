// Relay for live aircraft around Heathrow. The free ADS-B feeds don't allow
// browsers to read them directly, so this fetches on the page's behalf.
// Works as a Vercel Node function and with local-server.js.
const FEEDS = [
  { name: 'adsb.fi', url: 'https://opendata.adsb.fi/api/v3/lat/51.47/lon/-0.4543/dist/40' },
  { name: 'adsb.lol', url: 'https://api.adsb.lol/v2/lat/51.47/lon/-0.4543/dist/40' },
];
let cache = { at: 0, body: null };

module.exports = async function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Content-Type', 'application/json');

  if (Date.now() - cache.at > 10000) {
    const errors = [];
    for (const feed of FEEDS) {
      try {
        const r = await fetch(feed.url, {
          headers: { 'User-Agent': 'luftlinie-page (github.com/femifleming/luftlinie)' },
          signal: AbortSignal.timeout(6000),
        });
        if (!r.ok) throw new Error('HTTP ' + r.status);
        const data = await r.json();
        const ac = data.ac || data.aircraft;
        if (!Array.isArray(ac)) throw new Error('unexpected response');
        cache = { at: Date.now(), body: JSON.stringify({ source: feed.name, ac }) };
        break;
      } catch (e) {
        errors.push(feed.name + ': ' + e.message);
      }
    }
    if (Date.now() - cache.at > 30000) {
      res.statusCode = 502;
      return res.end(JSON.stringify({ errors }));
    }
  }
  res.setHeader('Cache-Control', 'public, s-maxage=10');
  res.end(cache.body);
};
