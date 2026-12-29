import assert from "node:assert/strict";
import test from "node:test";

import { Cart } from "./src/cart.ts";

const filled = () => {
  const cart = new Cart();
  cart.add("tea", 2500);
  cart.add("ice", 1000, 2);
  cart.add("bun", 1500);
  return cart;
};
const text = (cart: Cart) => cart.lines().map((line) => `${line.sku}${line.qty}`).join(" ");

test("adding more of something goes back to what it was", () => {
  const cart = filled();
  cart.add("tea", 2500, 4);
  assert.equal(cart.undo(), true);
  assert.equal(text(cart), "tea1 ice2 bun1");
  assert.equal(cart.undo(), true);
  assert.equal(text(cart), "tea1 ice2");
});

test("what was removed comes back to its place", () => {
  const cart = filled();
  cart.remove("tea");
  assert.equal(text(cart), "ice2 bun1");
  assert.equal(cart.undo(), true);
  assert.equal(text(cart), "tea1 ice2 bun1");
  assert.equal(cart.total(), 6000);
});

test("clearing can be undone, and then the steps before it", () => {
  const cart = filled();
  cart.clear();
  assert.equal(cart.undo(), true);
  assert.equal(text(cart), "tea1 ice2 bun1");
  assert.deepEqual([cart.undo(), cart.undo(), cart.undo(), cart.undo()], [true, true, true, false]);
  assert.equal(text(cart), "");
});

test("only the last ten are remembered", () => {
  const cart = new Cart();
  for (let turn = 0; turn < 13; turn++) cart.add("tea", 100);
  for (let turn = 0; turn < 10; turn++) assert.equal(cart.undo(), true);
  assert.equal(cart.undo(), false);
  assert.equal(text(cart), "tea3");
});

test("it goes on after undoing", () => {
  const cart = filled();
  cart.undo();
  cart.add("jam", 900);
  assert.equal(cart.undo(), true);
  assert.equal(text(cart), "tea1 ice2");
  assert.equal(new Cart().undo(), false);
});
