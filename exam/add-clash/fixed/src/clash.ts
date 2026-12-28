import { type Shift, span } from "./shift.ts";

/** คู่ของกะที่คนเดียวกันต้องทำพร้อมกัน */
export function clashes(shifts: Shift[]): [string, string][] {
  return shifts.flatMap((first, place) =>
    shifts
      .slice(place + 1)
      .filter((second) => first.person === second.person && overlap(span(first), span(second)))
      .map((second): [string, string] => [first.id, second.id]),
  );
}

function overlap([a, b]: [number, number], [c, d]: [number, number]): boolean {
  return a < d && c < b;
}
