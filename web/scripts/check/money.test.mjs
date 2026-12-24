// Money on screen (spec 38): the same figures as the backend's naming.amount (npm test).

import { test } from "node:test";
import assert from "node:assert/strict";
import { amount } from "../../src/lib/money.ts";

test("a fraction is shown when there is one, and only then", () => {
  assert.deepEqual([1200, 62, 90.5, 10.25, 8.275, 0].map(amount), ["1,200", "62", "90.50", "10.25", "8.275", "0"]);
});
