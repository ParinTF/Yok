import assert from "node:assert/strict";
import test from "node:test";

import { toCsv } from "./src/csv.ts";

const HEAD = ["เลขที่", "ลูกค้า", "ยอด"];
const order = (customer: string, total = 125050) => ({ id: "A1", customer, total });

/** อ่านแบบที่ Excel อ่าน จะครอบเครื่องหมายคำพูดทุกช่องหรือเฉพาะช่องที่จำเป็นก็ได้ */
function open(file: string): string[][] {
  assert.equal(file[0], "\uFEFF", "ไม่มี BOM");
  const rows = [[""]];
  let quoted = false;
  for (let at = 1; at < file.length; at++) {
    const row = rows[rows.length - 1];
    const letter = file[at];
    if (quoted && letter === '"' && file[at + 1] !== '"') quoted = false;
    else if (quoted) row[row.length - 1] += letter === '"' ? file[++at] : letter;
    else if (letter === '"') {
      assert.equal(row[row.length - 1], "", "เครื่องหมายคำพูดต้องอยู่ต้นช่อง");
      quoted = true;
    } else if (letter === ",") row.push("");
    else if (letter === "\r" && file[at + 1] === "\n") {
      rows.push([""]);
      at++;
    } else {
      assert.ok(!"\r\n".includes(letter), "บรรทัดต้องจบด้วย CRLF");
      row[row.length - 1] += letter;
    }
  }
  assert.deepEqual(rows.pop(), [""], "บรรทัดสุดท้ายต้องจบด้วย CRLF");
  return rows;
}

test("plain orders", () => {
  assert.deepEqual(open(toCsv([order("มะลิ"), { id: "A2", customer: "สมชาย", total: 5 }])), [
    HEAD,
    ["A1", "มะลิ", "1250.50"],
    ["A2", "สมชาย", "0.05"],
  ]);
});

test("no orders is just the head", () => {
  assert.deepEqual(open(toCsv([])), [HEAD]);
});

test("names that would break a table", () => {
  for (const name of ["บริษัท ก, จำกัด", 'ร้าน "มะลิ"', '"', "ก\nข"]) {
    assert.deepEqual(open(toCsv([order(name)])), [HEAD, ["A1", name, "1250.50"]]);
  }
});

test("big and round amounts", () => {
  for (const [total, shown] of [[100000000, "1000000.00"], [0, "0.00"], [-1999, "-19.99"]] as const) {
    assert.deepEqual(open(toCsv([order("ก", total)])), [HEAD, ["A1", "ก", shown]]);
  }
});
