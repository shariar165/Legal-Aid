// The analyzing screen's scratched counter (spec 36), run straight from the TypeScript source:
//   node --experimental-strip-types --test scripts/check/counter.test.mjs     (npm test)

import { test } from "node:test";
import assert from "node:assert/strict";
import { counterText, stepText } from "../../src/lib/citizen/counter.ts";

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
