/**
 * aelrsty webring — ring service
 *
 * Endpoints:
 *   GET /                  member directory (JSON)
 *   GET /lookup?url=<site> JSON: member, prev, next, position
 *   GET /prev?url=<site>  302 to previous member
 *   GET /next?url=<site>  302 to next member
 *   GET /random           302 to a random member (?url=<site> is never picked)
 *   GET /widget.js        embeddable widget script
 */

// Ring order: hosts first, then confirmed members.
// Keep in sync with the Official Webring list in webring.html, then redeploy.
const RING = [
  { name: "femishonuga", url: "https://femishonuga.com", tags: ["host"] },
  { name: "redeel", url: "https://redeel.org", tags: ["host"] },
  { name: "riftiee", url: "https://riftiee.com", tags: ["artist"] },
  { name: "cancelled.work", url: "https://cancelled.work", tags: ["community"] },
  { name: "Proto", url: "https://proto.garden", tags: ["sound"] },
  { name: "Tayla P. Roberge", url: "https://taylaproberge.cargo.site", tags: ["sound"] },
  { name: "William Hazard", url: "https://williamhazard.co", tags: ["sound"] },
  { name: "jaxter184", url: "https://wiki.jaxter184.net", tags: ["sound/code"] },
  { name: "Kelly Yan", url: "https://www.xkely.space", tags: ["digital garden/sound"] },
  { name: "Sacred Web", url: "https://sacred-web.vercel.app", tags: ["digital ritual"] }
];

// Hostname for matching: lowercase, strip "www.", ignore path/search.
function hostOf(input) {
  const s = String(input || "").trim();
  if (!s) return null;
  try {
    // Members may leave out the scheme: "riftiee.com/", "riftiee.com:443".
    const h = new URL(/^https?:\/\//i.test(s) ? s : "https://" + s).hostname;
    return h.startsWith("www.") ? h.slice(4) : h;
  } catch {
    return null;
  }
}

function findIndex(input) {
  const h = hostOf(input);
  if (!h) return -1;
  for (let i = 0; i < RING.length; i++) {
    if (hostOf(RING[i].url) === h) return i;
  }
  return -1;
}

function memberAt(i) {
  return RING[i];
}

const WIDGET_CODE = `(function(){
  var s = document.currentScript || document.querySelector('script[src*="ring.femishonuga.com/widget.js"]');
  var member = (s && s.getAttribute('data-member')) || location.href;
  var base = (s && s.src) ? s.src.replace(/widget\\.js.*$/, '') : 'https://ring.femishonuga.com/';
  fetch(base + 'lookup?url=' + encodeURIComponent(member), { method: 'GET' })
    .then(function(r){ if (!r.ok) return null; return r.json(); })
    .then(function(d){
      if (!d || !d.member) return; // not a ring member: render nothing
      var bar = document.createElement('div');
      bar.style.cssText = 'font-size:0.8em;color:#888;margin:0.5em 0';
      function link(href, label, title){
        var a = document.createElement('a');
        a.href = href; a.textContent = label; a.title = title;
        a.style.cssText = 'color:inherit;text-decoration:none';
        a.onmouseover = function(){ this.style.textDecoration = 'underline'; };
        a.onmouseout = function(){ this.style.textDecoration = 'none'; };
        return a;
      }
      bar.appendChild(link(base + 'prev?url=' + encodeURIComponent(d.member.url), '\\u2039 prev', 'Previous in the aelrsty webring'));
      bar.appendChild(document.createTextNode(' \\u00b7 '));
      bar.appendChild(link(base + 'random?url=' + encodeURIComponent(d.member.url), 'random', 'Random member'));
      bar.appendChild(document.createTextNode(' \\u00b7 '));
      bar.appendChild(link(base + 'next?url=' + encodeURIComponent(d.member.url), 'next \\u203a', 'Next in the aelrsty webring'));
      // Show the bar where the member put the script; a script in <head> has no place on the page.
      if (s && s.parentNode && !(document.head && document.head.contains(s))) s.parentNode.insertBefore(bar, s.nextSibling);
      else (document.body || document.documentElement).appendChild(bar);
    })
    .catch(function(){});
})();`;

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;
    const method = request.method;

    if (method === "OPTIONS") {
      return new Response(null, {
        status: 204,
        headers: corsHeaders({ "Access-Control-Allow-Methods": "GET, HEAD, OPTIONS" })
      });
    }
    if (method !== "GET" && method !== "HEAD") {
      return new Response("Method not allowed", { status: 405 });
    }

    // Directory
    if (path === "/" || path === "/members") {
      return json({
        name: "aelrsty webring",
        hosts: RING.slice(0, 2),
        members: RING.map((m, i) => ({ ...m, position: i, of: RING.length }))
      });
    }

    // Membership lookup (used by the widget to verify + get prev/next)
    if (path === "/lookup") {
      const i = findIndex(url.searchParams.get("url") || "");
      if (i === -1) return json({ found: false, member: null }, 404);
      return json({
        found: true,
        position: i,
        of: RING.length,
        member: RING[i],
        prev: memberAt((i - 1 + RING.length) % RING.length),
        next: memberAt((i + 1) % RING.length)
      });
    }

    // Navigation redirects
    if (path === "/random") {
      const from = findIndex(url.searchParams.get("url") || "");
      const others = RING.filter((_, i) => i !== from);
      return Response.redirect(others[Math.floor(Math.random() * others.length)].url, 302);
    }
    if (path === "/prev" || path === "/next") {
      const i = findIndex(url.searchParams.get("url") || "");
      if (i === -1) return new Response("Member not found", { status: 404 });
      const delta = path === "/next" ? 1 : -1;
      return Response.redirect(memberAt((i + delta + RING.length) % RING.length).url, 302);
    }

    // Embeddable widget script
    if (path === "/widget.js") {
      return new Response(WIDGET_CODE, {
        headers: {
          "Content-Type": "text/javascript; charset=utf-8",
          "Cache-Control": "public, max-age=300",
          ...corsHeaders()
        }
      });
    }

    return new Response("Not found", { status: 404 });
  }
};

function json(obj, status = 200) {
  return new Response(JSON.stringify(obj, null, 1), {
    status,
    headers: { "Content-Type": "application/json", ...corsHeaders() }
  });
}

function corsHeaders(extra = {}) {
  return {
    "Access-Control-Allow-Origin": "*",
    ...extra
  };
}
