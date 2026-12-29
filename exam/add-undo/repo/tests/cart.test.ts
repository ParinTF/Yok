import assert from "node:assert/strict";
import test from "node:test";

import { Cart } from "../src/cart.ts";

test("the same thing twice is one line", () => {
  const cart = new Cart();
  cart.add("tea", 2500);
  cart.add("tea", 2500, 2);
  assert.deepEqual(cart.lines(), [{ sku: "tea", price: 2500, qty: 3 }]);
  assert.equal(cart.total(), 7500);
});

test("changing the copy changes nothing", () => {
  const cart = new Cart();
  cart.add("tea", 2500);
  cart.lines()[0].qty = 99;
  assert.equal(cart.total(), 2500);
});
