import assert from "node:assert/strict";
import test from "node:test";

import { refund, total } from "./src/bill.ts";
import { percent } from "./src/money.ts";
import { split } from "./src/split.ts";

test("the refund is what was paid", () => {
  for (let price = 1; price <= 1000; price += 1) {
    const lines = [{ price, qty: 1 }];
    assert.equal(total(refund(lines)), -total(lines), `ราคา ${price}`);
  }
});

test("half goes away from zero", () => {
  assert.deepEqual([percent(250, 7), percent(-250, 7)], [18, -18]);
  assert.deepEqual([percent(40, 7), percent(-40, 7)], [3, -3]);
});

test("a refund is shared like the bill", () => {
  for (const [amount, people] of [
    [5, 2],
    [25, 10],
    [1000, 3],
    [7, 2],
  ]) {
    const back = split(-amount, people);
    assert.deepEqual(
      back.map((share) => -share),
      split(amount, people),
    );
  }
});
