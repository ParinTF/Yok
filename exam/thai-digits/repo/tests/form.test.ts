import assert from "node:assert/strict";
import test from "node:test";

import { readItem } from "../src/form.ts";

test("a filled line", () => {
  const filled = { name: " น้ำดื่ม ", count: "1,200", price: "7.5" };
  assert.deepEqual(readItem(filled), { name: "น้ำดื่ม", count: 1200, price: 750 });
});

test("says what is wrong", () => {
  assert.deepEqual(readItem({ name: "", count: "-1", price: "ฟรี" }), [
    "ยังไม่ได้กรอกชื่อ",
    "กรอกจำนวนผิด",
    "กรอกราคาผิด",
  ]);
});
