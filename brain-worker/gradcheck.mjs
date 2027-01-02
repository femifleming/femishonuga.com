// node gradcheck.mjs : the looped layer's learned change to R must point down the numeric gradient.
import assert from 'node:assert';
import { makeWorld } from './src/harness.mjs';
import boot from './gen/brain.mjs';
const w = makeWorld({ fetch: () => Promise.reject(new Error('offline')) });
const B = boot(w.G), d = B.dbg;
const R = d.P()[5]; for (let k = 0; k < R.length; k++) R[k] = (Math.random() - .5) * .3; // give the loop something to do
const [x, y] = d.ex(); w.G.LOOPS = 4;
d.loss(x, y); console.log('loops used', d.nl()); assert.ok(d.nl() > 1);
const before = d.P().map(b => b.slice()), lr = 1e-4;
d.learn([x, y], lr);
const after = d.P().map(b => b.slice()); d.P().forEach((b, k) => b.set(before[k]));
for (const blk of [5, 1, 0]) {
  const W = d.P()[blk], dW = after[blk].map((v, k) => v - before[blk][k]);
  const idx = [...dW.keys()].sort((a, b) => Math.abs(dW[b]) - Math.abs(dW[a])).slice(0, 12);
  let dot = 0, na = 0, nn = 0;
  for (const k of idx) {
    const e = 1e-2, r0 = W[k]; W[k] = r0 + e; const lp = d.loss(x, y); W[k] = r0 - e; const lm = d.loss(x, y); W[k] = r0;
    const g = (lp - lm) / (2 * e); dot += -dW[k] * g; na += dW[k] ** 2; nn += g * g;
  }
  const cos = dot / Math.sqrt(na * nn); console.log('block', blk, 'cosine(update, -gradient)', cos.toFixed(4));
  assert.ok(cos > 0.99, 'backprop matches the numeric gradient');
}
console.log('gradcheck ok');
