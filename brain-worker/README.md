# brain-worker

Paused 2027-01-01, see HANDOFF.md. The brain will live on Femi's own server as a Node process; the Cloudflare files are kept only as a reference and are not to be deployed.

The sadnoise brain, living online. A Durable Object runs the script of `../femi-brain-3d.html` all day with virtual time (no screen), wakes every minute to think and train, and keeps its state. The page checks in on it.

- `node build.mjs` after every change to the page: it copies the page's script into `gen/brain.mjs`.
- `node test.mjs` lives 30 virtual minutes, then saves and restores (about 80 s). `node gradcheck.mjs` checks the looped layer's learning against a numeric gradient.
- `wrangler dev` runs it locally on http://localhost:8787.
- `BRAIN_URL` in the loader at the end of `femi-brain-3d.html` stays empty until the server runs: the page then thinks on its own in the browser, as before.
- `GET /state` full state, `GET /state?lite=1` without weights, `POST /event` `{k:"ask"|"teach"|"choose", t, i}` from visitors (20 a minute per address).
