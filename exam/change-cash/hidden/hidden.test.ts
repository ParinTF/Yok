import assert from "node:assert/strict";
import test from "node:test";

import { change } from "./src/change.ts";
import { due } from "./src/due.ts";
import { footer } from "./src/receipt.ts";

test("cash goes down in quarters", () => {
  for (const [amount, collected] of [[10040, 10025], [10024, 10000], [10025, 10025], [10099, 10075], [10000, 10000], [12, 0]])
    assert.equal(due(amount, "cash"), collected);
  assert.equal(due(10099, "transfer"), 10099);
});

test("the receipt agrees", () => {
  assert.deepEqual(footer(10040, "cash"), ["รวม 100.40", "ปัดเศษ -0.15", "เก็บ 100.25"]);
  assert.deepEqual(footer(10099, "cash"), ["รวม 100.99", "ปัดเศษ -0.24", "เก็บ 100.75"]);
  assert.deepEqual(footer(10050, "cash"), ["รวม 100.50", "เก็บ 100.50"]);
  assert.deepEqual(footer(10040, "transfer"), ["รวม 100.40", "เก็บ 100.40"]);
});

test("so does the change", () => {
  assert.equal(change(10040, 10025), 0);
  assert.equal(change(10040, 20000), 9975);
  assert.throws(() => change(10040, 10024), RangeError);
});
