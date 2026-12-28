import assert from "node:assert/strict";
import test from "node:test";

import { listLink, readChoice } from "./src/links.ts";
import { pager } from "./src/pager.ts";
import { lineLink } from "./src/share.ts";

const same = (choice: Parameters<typeof listLink>[0]) =>
  assert.deepEqual(readChoice(listLink(choice)), choice);

test("the next page keeps the words", () => {
  const next = pager({ words: "A&W", brands: [], page: 1 }, 3).next;
  assert.deepEqual(readChoice(next ?? ""), { words: "A&W", brands: [], page: 2 });
});

test("any words survive", () => {
  for (const words of ["A&W", "c++", "50% off", "#1", "ชา เย็น", "a=b?c", ""]) {
    same({ words, brands: [], page: 2 });
  }
});

test("brands survive too", () => {
  same({ words: "drill", brands: ["Black & Decker", "3M+", "M&M's"], page: 1 });
});

test("the shared text arrives whole", () => {
  const choice = { words: "A&W", brands: ["Black & Decker"], page: 2 };
  const text = new URL(lineLink("ของ A&B #1", choice)).searchParams.get("text") ?? "";
  const [title, link] = text.split("\n");
  assert.equal(title, "ของ A&B #1");
  assert.deepEqual(readChoice(link), choice);
});
