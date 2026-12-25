/**
 * Cloudflare Worker proxy for OpenSky Network API
 * Adds CORS headers to allow femishonuga.com to access live aviation data
 * OpenSky Network API: https://opensky-network.org/api/states/all
 */

const OPENSKY_URL = 'https://opensky-network.org/api/states/all';

// Sent on every response, errors included, so the page can read what went wrong.
const CORS_HEADERS = {
  'Access-Control-Allow-Origin': 'https://femishonuga.com',
  'Access-Control-Allow-Methods': 'GET, OPTIONS',
  'Access-Control-Allow-Headers': 'Content-Type, Authorization',
  'Access-Control-Max-Age': '86400',
};

export default {
  async fetch(request) {
    if (request.method === 'OPTIONS') {
      return new Response(null, { status: 204, headers: CORS_HEADERS });
    }
    if (request.method !== 'GET') {
      return new Response('Method not allowed', { status: 405, headers: CORS_HEADERS });
    }

    try {
      const response = await fetch(OPENSKY_URL, {
        headers: {
          'Accept': 'application/json',
          'User-Agent': 'Luftlinie/1.0 (live flight visualization)'
        }
      });
      const body = await response.text();

      let isJson = true;
      try {
        JSON.parse(body);
      } catch {
        isJson = false;
      }

      return new Response(body, {
        status: response.status,
        headers: {
          ...CORS_HEADERS,
          'Content-Type': isJson ? 'application/json' : 'text/plain; charset=utf-8',
          // Only cache good data, so an OpenSky error isn't kept for 30 seconds.
          'Cache-Control': response.ok && isJson ? 'public, max-age=30' : 'no-store',
        },
      });
    } catch (error) {
      console.error('Proxy error:', error);
      return new Response(
        JSON.stringify({ error: 'Failed to fetch from OpenSky Network', message: error.message }),
        {
          status: 502,
          headers: { ...CORS_HEADERS, 'Content-Type': 'application/json', 'Cache-Control': 'no-store' },
        }
      );
    }
  },
};
