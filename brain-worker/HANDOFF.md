# Handoff: the live brain (paused 2027-01-01)

Read this first when Femi says the new server is ready.

## Decisions

- No Cloudflare. Femi is not paying for a plan, and the free plan cannot run this (10 ms of CPU per request; one thought cycle needs 3 to 4 s). The Cloudflare files (`wrangler.toml`, `src/index.js`) stay only as a reference for the endpoints. Do not deploy them.
- The site is moving off GitHub to Femi's own server. The brain will live there as one long-running Node process.
- No commit or push of this work until Femi asks.

## Done (in the page, live once the page is uploaded)

Both `../femi-brain-3d.html` and `../brain-upload/femi-brain-3d.html` have the same code (only the data differs). Edit both.

- Looped hidden layer (after the Dory2.0 paper): the 6th weight block `P[5]` (H×H), adaptive stop, random 1 to 4 loops while training. Thoughts get 3 loops, dreams 6. Starts at zero, so old weights load unchanged.
- Four drafts per thought, graded and learned by group advantage (GRPO, multi-harness RL). Scores are in `M.rw`.
- Held-out test set `TEST` (every 25th awake example). `probe` is drawn from it.
- Visitor queue `M.dayq` (surprise first) replayed in sleep. Synaptic downscaling ×0.997 on waking. Dopamine scales the temperature. Surprising synced pages are tagged for sleep.
- Fixed a crash that already existed: asking before the first brain tick (`BX.adj` was null).
- A loader at the end of the page: `const BRAIN_URL=''`. While it is empty, the page thinks on its own in the browser, as before. When set, the page loads the server's brain, stops its own thinking and training, and pulls `/state?lite=1` every 20 s and the full state every 5 min. Ask, teach and choose are posted to `/event`.
- The patch script and the untouched pages from before the change were only in the session scratchpad and are gone. The pages are not in git here, so there is no undo except the site's old copy on GitHub.

## Tested on 2027-01-01

- `node test.mjs`: boot, 30 virtual minutes, a sleep change, private text refused, ask, teach, save and restore.
- `node gradcheck.mjs`: loop, input and embedding weights match the numeric gradient (cosine 1.0000).
- The live page against a local server (wrangler dev) in a browser, and the offline page in a browser. Both worked and looked unchanged.

## To do when the server is ready

1. Ask Femi: the server's OS, whether Node 18 or newer can run there (Node 24 was used here), and which web server fronts it (nginx, Caddy, Apache). Check the environment before writing anything.
2. Write `server.mjs` (small, no dependencies) reusing `src/harness.mjs` and `gen/brain.mjs` exactly as `src/index.js` does:
   - Boot once: `makeWorld({ now, fetch, restore })`, then `boot(w.G)`.
   - Every 60 s: `w.jump(now - 120e3)`, `w.advance(now - w.now)`, `B.train(300)`, then save.
   - Save `B.snap()` to disk: `M`, `steps` and `key` as JSON, and `P` as one binary file. Write to a temp file and rename, so a crash never leaves half a brain.
   - On boot, if the key changed (the page's data changed), re-teach `M.taught` (see `load()` in `src/index.js`).
   - The same endpoints as `src/index.js`: `GET /state`, `GET /state?lite=1`, `POST /event` with a 2 KB limit, 20 a minute per address, and the `null` means refused.
   - Listen on 127.0.0.1 only. The web server proxies `/brain/` to it, so `BRAIN_URL='/brain'` is same-origin and needs no CORS.
3. Keep it running with systemd (or whatever the server uses), restarting on failure.
4. Run `node build.mjs` every time the page changes, then restart the brain process.
5. Set `BRAIN_URL` in both pages, upload, and check in a browser that `window.LIVE` is set.
6. Tell Femi what it costs: about 3 to 4 s of CPU a minute (5 to 7 % of one core) and a few hundred MB of memory. Measured on the Mac, not on the server.

## Gotchas

- The harness fakes a browser. If the page gains a new browser feature, boot fails with `ReferenceError: X is not defined`: add `X` to `names` in `build.mjs` and `X: stub()` in `src/harness.mjs`.
- Time is virtual. Never add a loop to the page that waits on `Date.now()` or `performance.now()`. Server training goes through `BRAIN.train(n)` because `window.PAUSE` is true.
- The harness says it is at `https://femishonuga.com/femi-brain-3d.html`. `sync()` crawls the site from that address (every 6 h on the server) and only runs on hosts matching `femishonuga|localhost|127.0|github.io`. If the domain changes, update both.
- `sync()` on the server uses a regex `DOMParser` in the harness, so it may pick up less text than the browser does.
- Whatever visitors teach is public in `/state`.
- The page pings a local voice server at 127.0.0.1:8765 (`brain.py`). On the server that fails quietly, unless `brain.py` runs there too.
- `gen/brain.mjs` is 3 MB and generated, so don't edit it. It is fine if it gets uploaded with the site.
