const MEMBERS = [
  { name: "riftiee", url: "https://riftiee.com/", tags: ["artist"] },
  { name: "cancelled.work", url: "https://cancelled.work", tags: ["community"] },
  { name: "Proto", url: "https://proto.garden/", tags: ["sound"] },
  { name: "Tayla P. Roberge", url: "https://taylaproberge.cargo.site/", tags: ["sound"] },
  { name: "William Hazard", url: "https://williamhazard.co", tags: ["sound"] },
  { name: "jaxter184", url: "https://wiki.jaxter184.net/", tags: ["sound", "code"] },
  { name: "Kelly Yan", url: "https://www.xkely.space/", tags: ["digital garden", "sound"] },
  { name: "Sacred Web", url: "https://sacred-web.vercel.app/", tags: ["digital ritual"] }
];

const DOMAIN = "femishonuga.com";

function corsResponse(body, opts = {}) {
  const defaults = {
    status: 200,
    headers: {
      "Content-Type": "application/json",
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type",
    },
  };
  const resp = { ...defaults, ...opts };
  resp.headers = { ...defaults.headers, ...resp.headers };
  return new Response(body, resp);
}

export default {
  async fetch(request, env, ctx) {
    const url = new URL(request.url);
    const pathname = url.pathname;
    const method = request.method;

    // CORS preflight
    if (method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: {
          "Access-Control-Allow-Origin": "*",
          "Access-Control-Allow-Methods": "GET, OPTIONS",
          "Access-Control-Allow-Headers": "Content-Type",
        },
      });
    }

    // Only handle GET
    if (method !== "GET") {
      return new Response("Method not allowed", { status: 405 });
    }

    // Get member info from URL
    // Routes:
    //   /           - list all members as JSON
    //   /?url=...   - get index of specific member
    //   /next       - redirect to next member (requires ?url=callback or header)
    //   /prev       - redirect to previous member
    //   /random     - redirect to random member

    // Check for URL-encoded member in query param
    const memberUrl = url.searchParams.get("url");

    // Full member list
    if (pathname === "/" || pathname === "/members") {
      if (memberUrl) {
        const decoded = decodeURIComponent(memberUrl);
        return corsResponse(JSON.stringify({
          ...indexOf(decoded),
          members: MEMBERS.map((m, i) => ({ name: m.name, position: i, tags: m.tags }))
        }));
      }
      return corsResponse(JSON.stringify({ members: MEMBERS }));
    }

    // Random redirect
    if (pathname === "/random") {
      const member = MEMBERS[Math.floor(Math.random() * MEMBERS.length)];
      return Response.redirect(member.url, 302);
    }

    // Next member redirect
    if (pathname === "/next") {
      if (!memberUrl) {
        return new Response("Missing url parameter", { status: 400 });
      }
      const idx = indexOf(decodeURIComponent(memberUrl));
      if (!idx) return new Response("Member not found", { status: 404 });
      const next = MEMBERS[(idx.pos + 1) % MEMBERS.length];
      return Response.redirect(next.url, 302);
    }

    // Previous member redirect
    if (pathname === "/prev") {
      if (!memberUrl) {
        return new Response("Missing url parameter", { status: 400 });
      }
      const idx = indexOf(decodeURIComponent(memberUrl));
      if (!idx) return new Response("Member not found", { status: 404 });
      const prev = MEMBERS[(idx.pos - 1 + MEMBERS.length) % MEMBERS.length];
      return Response.redirect(prev.url, 302);
    }

    // Index lookup for a URL
    const idx = indexOf(decodeURIComponent(memberUrl || url.pathname));
    if (idx) {
      return corsResponse(JSON.stringify({
        position: idx.pos,
        prev: MEMBERS[(idx.pos - 1 + MEMBERS.length) % MEMBERS.length],
        next: MEMBERS[(idx.pos + 1) % MEMBERS.length],
        member: MEMBERS[idx.pos]
      }));
    }

    return new Response("Not found", { status: 404 });
  },
};

function indexOf(targetUrl) {
  const normalized = normalize(targetUrl);
  for (let i = 0; i < MEMBERS.length; i++) {
    if (normalize(MEMBERS[i].url) === normalized || MEMBERS[i].name === normalized) {
      return { pos: i, url: normalized };
    }
  }
  return null;
}

function normalize(input) {
  try {
    const url = new URL(input);
    url.search = "";
    url.hash = "";
    return url.toString().replace(/\/$/, "");
  } catch {
    return input.replace(/[\/\?#].*$/, "");
  }
}