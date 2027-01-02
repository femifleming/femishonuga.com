// node test.mjs : boots the brain headless, lets it live for a few virtual hours, saves, restores, and checks the new learning.
import assert from 'node:assert';
import { makeWorld } from './src/harness.mjs';
import boot from './gen/brain.mjs';
const noNet = () => Promise.reject(new Error('offline test'));
const errs = [];
let w = makeWorld({ fetch: noNet }); w.G.onerror = e => errs.push(e.stack.split('\n').slice(0, 2).join(' '));
let t0 = performance.now();
const B = boot(w.G);
console.log('boot ms', (performance.now() - t0) | 0, 'key', B.key);
t0 = performance.now(); B.train(1000); console.log('1000 steps ms', (performance.now() - t0) | 0);
t0 = performance.now();
let sleeps = 0, was = null; for (let m = 0; m < 30; m++) { w.advance(60e3); B.train(100); const a = B.snap().M.live.asleep; if (was !== null && a !== was) sleeps++; was = a; }
console.log("sleep changes", sleeps);
await w.settle();
console.log('30 virtual minutes ms', (performance.now() - t0) | 0, 'errors', errs.length);
console.log([...new Set(errs)].slice(0, 5).join('\n'));
let S = B.snap();
console.log('events', S.M.events.length, 'said', S.M.said.length, 'rw', JSON.stringify(S.M.rw.by), 'hist', S.M.hist.length, 'asleep', S.M.live.asleep);
console.log('M json KB', (JSON.stringify(S.M).length / 1024) | 0, 'P blocks', S.P.length, S.P.map(p => p.length).join(','));
// visitors
assert.equal(B.act('teach', 'my email is a@b.com'), null, 'private text refused');
assert.equal(B.act('choose', undefined, 1e9), null, 'bad id refused');
assert.equal(B.act('teach', 'the balloon drifts over the river at night'), '');
const said = B.act('ask', 'what do you dream about?');
console.log('ask ->', JSON.stringify(said));
assert.ok(S.M.dayq.length >= 1, 'visitor text queued for sleep');
// loops: R learned something and the restore keeps it
const R = S.P[5]; const rn = Math.hypot(...R); console.log('R norm', rn.toFixed(4));
assert.ok(rn > 0, 'loop weights trained');
const steps = S.steps, snapM = structuredClone(S.M), snapP = S.P.map(p => p.slice());
w = makeWorld({ fetch: noNet, now: w.now + 3600e3, restore: { key: B.key, M: snapM, steps, P: snapP } });
const B2 = boot(w.G); const S2 = B2.snap();
assert.equal(S2.steps, steps); assert.equal(S2.M.taught.at(-1), 'the balloon drifts over the river at night');
assert.deepEqual([...S2.P[5].slice(0, 20)], [...snapP[5].slice(0, 20)]);
console.log('restore ok, steps', steps);
