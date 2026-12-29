import { due } from "./due.ts";

/** เงินทอนเมื่อจ่ายเงินสดมา paid สตางค์ คิดจากยอดที่เก็บจริง จ่ายมาไม่พอให้ RangeError */
export function change(amount: number, paid: number): number {
  const left = paid - due(amount, "cash");
  if (left < 0) throw new RangeError("เงินไม่พอ");
  return left;
}
