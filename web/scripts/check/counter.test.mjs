// The analyzing screen's scratched counter (spec 36), run straight from the TypeScript source:
//   node --experimental-strip-types --test scripts/check/counter.test.mjs     (npm test)

import { test } from "node:test";
import assert from "node:assert/strict";
import { countStep, counterText, stepFraction, stepText } from "../../src/lib/citizen/counter.ts";

test("counter: real percent, clamped and rounded", () => {
  assert.equal(counterText(-5, "en").digits, "0");
  assert.equal(counterText(140, "en").digits, "100");
  assert.equal(counterText(37.5, "en").digits, "38");
  assert.equal(counterText(Number.NaN, "en").digits, "0");
  assert.equal(counterText(38, "en").sign, "%");
});

test("counter: Bangla digits in Bangla", () => {
  assert.equal(counterText(38, "bn").digits, "৩৮");
  assert.equal(counterText(100, "bn").digits, "১০০");
});

test("step eyebrow: 1-based, held on the last step once all are done", () => {
  assert.equal(stepText(1, 4, "bn"), "ধাপ ২ / ৪");
  assert.equal(stepText(1, 4, "en"), "Step 2 of 4");
  assert.equal(stepText(4, 4, "en"), "Step 4 of 4");
  assert.equal(stepText(-1, 4, "en"), "Step 1 of 4");
});

test("count-up: visits the numbers on the way, faster when far, one at a time when close", () => {
  const seen = [13];
  while (seen.at(-1) !== 38) seen.push(countStep(seen.at(-1), 38));
  assert.ok(seen.length > 8, `counts in many ticks, not one jump: ${seen}`);
  assert.deepEqual(seen.slice(-3), [36, 37, 38]);
  assert.ok(seen.every((v, i) => i === 0 || v > seen[i - 1]), "always forward");
  assert.equal(countStep(50, 50), 50);
  assert.equal(countStep(40, 38), 39);
});

test("step creep: starts a little in, grows, never reaches the step's end", () => {
  assert.equal(stepFraction(0), 0.1);
  assert.ok(stepFraction(30_000) > 0.55 && stepFraction(30_000) < 0.65);
  assert.ok(stepFraction(10 * 60_000) < 0.9);
  assert.ok(stepFraction(5_000) < stepFraction(6_000));
  assert.equal(stepFraction(-5), 0.1);
});
