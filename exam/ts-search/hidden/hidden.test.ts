import assert from "node:assert/strict";
import test from "node:test";

import { highlight } from "./src/highlight.ts";
import { search } from "./src/search.ts";

const names = ["C++ เบื้องต้น", "ปลั๊ก 3.5 มม.", "รุ่น 315", "ราคา (ลด)", "a|b", "C:\\work", "ภาษา c"];
const products = names.map((name) => ({ name, price: 1 }));
const found = (words: string) => search(products, words).map((product) => product.name);

test("every sign is just a sign", () => {
  assert.deepEqual(found("c++"), ["C++ เบื้องต้น"]);
  assert.deepEqual(found("3.5"), ["ปลั๊ก 3.5 มม."]);
  assert.deepEqual(found("(ลด)"), ["ราคา (ลด)"]);
  assert.deepEqual(found("(ลด"), ["ราคา (ลด)"]);
  assert.deepEqual(found("a|b"), ["a|b"]);
  assert.deepEqual(found("c:\\"), ["C:\\work"]);
  assert.deepEqual(found("C"), ["C++ เบื้องต้น", "C:\\work", "ภาษา c"]);
});

test("what stands out is what was found", () => {
  assert.deepEqual(highlight("หนังสือ C++ เล่ม 1", "c++"), [
    { text: "หนังสือ ", found: false },
    { text: "C++", found: true },
    { text: " เล่ม 1", found: false },
  ]);
  assert.deepEqual(highlight("รุ่น 315", "3.5"), [{ text: "รุ่น 315", found: false }]);
  assert.deepEqual(highlight("ราคา (ลด) (ลด)", "(ลด)").filter((part) => part.found).length, 2);
  assert.equal(highlight("ราคา (ลด) มาก", "(ลด)").map((part) => part.text).join(""), "ราคา (ลด) มาก");
});
