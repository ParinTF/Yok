import { percent } from "./money.ts";

export const VAT = 7;

export interface Line {
  price: number; // ต่อชิ้น เป็นสตางค์
  qty: number; // ติดลบคือคืนของ
}

export function total(lines: Line[]): number {
  const goods = lines.reduce((sum, line) => sum + line.price * line.qty, 0);
  return goods + percent(goods, VAT);
}

/** รายการของบิลที่คืนทั้งใบ */
export function refund(lines: Line[]): Line[] {
  return lines.map((line) => ({ ...line, qty: -line.qty }));
}
