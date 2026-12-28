import assert from "node:assert/strict";
import test from "node:test";

import { readItem } from "./src/form.ts";
import { readCount, readPrice } from "./src/number.ts";

test("counts in Thai digits", () => {
  assert.deepEqual(["๑๒", " ๑,๒๓๔ ", "๐", "1๒", "๐๑๒๓๔๕๖๗๘๙"].map(readCount), [12, 1234, 0, 12, 123456789]);
});

test("prices too", () => {
  assert.deepEqual(["๒๕.๕๐", "๑,๐๐๐", "7.๕"].map(readPrice), [2550, 100000, 750]);
});

test("still not everything is a number", () => {
  assert.deepEqual(["สิบสอง", "-๑", "๑.๕", "", "๑ ๒"].map(readCount), [null, null, null, null, null]);
  assert.deepEqual(["๑.๒๓๔", "๑.", "ฟรี"].map(readPrice), [null, null, null]);
});

test("the name stays as it was typed", () => {
  const filled = { name: "น้ำดื่ม ๖๐๐ มล.", count: "๑๒", price: "๗.๕๐" };
  assert.deepEqual(readItem(filled), { name: "น้ำดื่ม ๖๐๐ มล.", count: 12, price: 750 });
});
