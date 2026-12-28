import assert from "node:assert/strict";
import test from "node:test";

import { listLink, readChoice } from "../src/links.ts";
import { pager } from "../src/pager.ts";
import { lineLink } from "../src/share.ts";

const mugs = { words: "mug", brands: ["ikea", "muji"], page: 1 };

test("the first page has no number", () => {
  assert.equal(listLink(mugs), "/products?q=mug&brand=ikea&brand=muji");
});

test("a link can be read back", () => {
  assert.deepEqual(readChoice(listLink({ ...mugs, page: 3 })), { ...mugs, page: 3 });
});

test("the pager stops at both ends", () => {
  assert.equal(pager(mugs, 2).back, null);
  assert.equal(pager({ ...mugs, page: 2 }, 2).next, null);
});

test("sharing opens LINE", () => {
  assert.ok(lineLink("mugs", mugs).startsWith("https://line.me/R/share?text=mugs"));
});
