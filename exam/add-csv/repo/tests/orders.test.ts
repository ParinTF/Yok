import assert from "node:assert/strict";
import test from "node:test";

import { showBaht } from "../src/money.ts";
import { sum } from "../src/orders.ts";

test("orders add up", () => {
  const orders = [
    { id: "A1", customer: "มะลิ", total: 125050 },
    { id: "A2", customer: "สมชาย", total: 100 },
  ];
  assert.equal(showBaht(sum(orders)), "1,251.50");
});
