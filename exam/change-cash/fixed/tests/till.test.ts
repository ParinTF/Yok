import assert from "node:assert/strict";
import test from "node:test";

import { change } from "../src/change.ts";
import { due } from "../src/due.ts";
import { footer } from "../src/receipt.ts";

test("cash goes down in steps of 25", () => {
  assert.equal(due(10040, "cash"), 10025);
  assert.equal(due(10000, "cash"), 10000);
  assert.equal(due(10040, "transfer"), 10040);
});

test("the receipt says what was rounded", () => {
  assert.deepEqual(footer(10040, "cash"), ["รวม 100.40", "ปัดเศษ -0.15", "เก็บ 100.25"]);
  assert.deepEqual(footer(10040, "transfer"), ["รวม 100.40", "เก็บ 100.40"]);
});

test("change comes from what is collected", () => {
  assert.equal(change(10040, 20000), 9975);
  assert.throws(() => change(10000, 9000), RangeError);
});
