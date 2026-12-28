import assert from "node:assert/strict";
import test from "node:test";

import { hours, type Shift } from "../src/shift.ts";

test("a night shift ends the next day", () => {
  const night: Shift = { id: "1", person: "มะลิ", day: "2026-12-28", start: "22:00", end: "06:00" };
  assert.equal(hours([night], "มะลิ"), 8);
  assert.equal(hours([night], "สมชาย"), 0);
});
