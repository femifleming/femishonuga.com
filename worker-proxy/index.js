/**
 * Cloudflare Worker proxy for OpenSky Network API
 * Adds CORS headers to allow femishonuga.com to access live aviation data
 * OpenSky Network API: https://opensky-network.org/api/states/all
 */

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    
    // Only handle GET requests
    if (request.method !== 'GET') {
      return new Response('Method not allowed', { status: 405 });
    }
    
    // Build the OpenSky API URL - fetch all current states
    const openskyUrl = 'https://opensky-network.org/api/states/all';
    
    try {
      const response = await fetch(openskyUrl, {
        headers: {
          'Accept': 'application/json',
          'User-Agent': 'Luftlinie/1.0 (live flight visualization)'
        }
      });
      
      const responseText = await response.text();
      
      let data;
      try {
        data = JSON.parse(responseText);
      } catch (e) {
        return new Response(responseText, {
          status: response.status,
          headers: { 'Content-Type': 'application/json' }
        });
      }
      
      // Build CORS-enabled response
      const corsHeaders = {
        'Access-Control-Allow-Origin': 'https://femishonuga.com',
        'Access-Control-Allow-Methods': 'GET, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type, Authorization',
        'Access-Control-Max-Age': '86400',
      };
      
      // Forward relevant headers from OpenSky, adding CORS
      const enhancedHeaders = new Headers({
        ...Object.fromEntries(response.headers.entries()),
        'Access-Control-Allow-Origin': 'https://femishonuga.com',
        'Cache-Control': 'public, max-age=30', // Cache for 30 seconds
      });
      
      // Remove headers that shouldn't be forwarded
      enhancedHeaders.delete('transfer-encoding');
      enhancedHeaders.delete('content-length');
      
      return new Response(JSON.stringify(data), {
        status: response.status,
        headers: enhancedHeaders,
      });
      
    } catch (error) {
      console.error('Proxy error:', error);
      return new Response(
        JSON.stringify({ error: 'Failed to fetch from OpenSky Network', message: error.message }),
        { status: 502, headers: { 'Content-Type': 'application/json' } }
      );
    }
  },
  
  // Handle OPTIONS requests for CORS preflight
  async options(request) {
    return new Response(null, {
      status: 204,
      headers: {
        'Access-Control-Allow-Origin': 'https://femishonuga.com',
        'Access-Control-Allow-Methods': 'GET, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type, Authorization',
      },
    });
  },
};