import assert from "node:assert/strict";
import test from "node:test";

import { toCsv } from "./src/csv.ts";

const HEAD = "\uFEFFเลขที่,ลูกค้า,ยอด\r\n";
const order = (customer: string, total = 125050) => ({ id: "A1", customer, total });

test("plain orders", () => {
  assert.equal(
    toCsv([order("มะลิ"), { id: "A2", customer: "สมชาย", total: 5 }]),
    `${HEAD}A1,มะลิ,1250.50\r\nA2,สมชาย,0.05\r\n`,
  );
});

test("no orders is just the head", () => {
  assert.equal(toCsv([]), HEAD);
});

test("names that would break a table", () => {
  assert.equal(toCsv([order("บริษัท ก, จำกัด")]), `${HEAD}A1,"บริษัท ก, จำกัด",1250.50\r\n`);
  assert.equal(toCsv([order('ร้าน "มะลิ"')]), `${HEAD}A1,"ร้าน ""มะลิ""",1250.50\r\n`);
  assert.equal(toCsv([order("ก\nข")]), `${HEAD}A1,"ก\nข",1250.50\r\n`);
});

test("big and round amounts", () => {
  assert.equal(toCsv([order("ก", 100000000)]), `${HEAD}A1,ก,1000000.00\r\n`);
  assert.equal(toCsv([order("ก", 0)]), `${HEAD}A1,ก,0.00\r\n`);
  assert.equal(toCsv([order("ก", -1999)]), `${HEAD}A1,ก,-19.99\r\n`);
});
