import { due, type Way } from "./due.ts";

const baht = (satang: number) => (satang / 100).toFixed(2);

/**
 * ท้ายใบเสร็จ บรรทัดปัดเศษคือยอดที่เก็บจริงต่างจากราคาของเท่าไหร่ เก็บเกินเป็นบวก เก็บขาดเป็นลบ
 * ถ้าไม่ต่างกันไม่ต้องมีบรรทัดนี้
 */
export function footer(amount: number, way: Way): string[] {
  const rounded = due(amount, way) - amount;
  const lines = [`รวม ${baht(amount)}`];
  if (rounded) lines.push(`ปัดเศษ ${rounded > 0 ? "+" : "-"}${baht(Math.abs(rounded))}`);
  lines.push(`เก็บ ${baht(amount + rounded)}`);
  return lines;
}
