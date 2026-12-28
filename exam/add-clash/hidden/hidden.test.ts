import assert from "node:assert/strict";
import test from "node:test";

import { clashes } from "./src/clash.ts";

const shift = (id: string, day: number, start: string, end: string, person = "มะลิ") => ({
  id,
  person,
  day: `2026-12-${day}`,
  start,
  end,
});

test("two at once", () => {
  assert.deepEqual(clashes([shift("a", 28, "08:00", "16:00"), shift("b", 28, "15:59", "20:00")]), [
    ["a", "b"],
  ]);
  assert.deepEqual(clashes([shift("a", 28, "08:00", "16:00"), shift("b", 28, "16:00", "20:00")]), []);
  assert.deepEqual(clashes([shift("a", 28, "08:00", "16:00"), shift("b", 29, "08:00", "16:00")]), []);
});

test("other people do not matter", () => {
  assert.deepEqual(
    clashes([shift("a", 28, "08:00", "16:00"), shift("b", 28, "08:00", "16:00", "สมชาย")]),
    [],
  );
});

test("a night shift reaches into the next day", () => {
  const night = shift("night", 28, "22:00", "06:00");
  assert.deepEqual(clashes([shift("early", 29, "05:00", "13:00"), night]), [["early", "night"]]);
  assert.deepEqual(clashes([night, shift("morning", 29, "06:00", "14:00")]), []);
});

test("one long shift against several", () => {
  const long = shift("long", 28, "08:00", "20:00");
  const parts = [
    shift("x", 28, "09:00", "10:00"),
    long,
    shift("y", 28, "11:00", "12:00"),
    shift("z", 28, "18:00", "21:00"),
  ];
  assert.deepEqual(clashes(parts), [
    ["x", "long"],
    ["long", "y"],
    ["long", "z"],
  ]);
});

test("the list that was given stays as it is", () => {
  const given = [shift("b", 29, "08:00", "16:00"), shift("a", 28, "08:00", "16:00")];
  clashes(given);
  assert.deepEqual(
    given.map((each) => each.id),
    ["b", "a"],
  );
  assert.deepEqual(clashes([]), []);
});
