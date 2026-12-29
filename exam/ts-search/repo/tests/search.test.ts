import assert from "node:assert/strict";
import test from "node:test";

import { highlight } from "../src/highlight.ts";
import { search } from "../src/search.ts";

const books = [
  { name: "Python ฉบับกระเป๋า", price: 250 },
  { name: "สมุดโน้ต", price: 45 },
];

test("case does not matter", () => {
  assert.deepEqual(search(books, " python "), [books[0]]);
  assert.deepEqual(search(books, "java"), []);
});

test("the word that was found stands out", () => {
  assert.deepEqual(highlight("สมุดโน้ตเล่มเล็ก", "โน้ต"), [
    { text: "สมุด", found: false },
    { text: "โน้ต", found: true },
    { text: "เล่มเล็ก", found: false },
  ]);
  assert.deepEqual(highlight("สมุด", ""), [{ text: "สมุด", found: false }]);
});
