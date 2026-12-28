import assert from "node:assert/strict";
import test from "node:test";

import { refund, total } from "../src/bill.ts";
import { split } from "../src/split.ts";

test("tax is added", () => {
  assert.equal(total([{ price: 10000, qty: 2 }]), 21400);
});

test("a refund gives the money back", () => {
  const lines = [{ price: 10000, qty: 2 }];
  assert.equal(total(refund(lines)), -21400);
});

test("the last one pays what is left", () => {
  assert.deepEqual(split(1000, 3), [333, 333, 334]);
});
