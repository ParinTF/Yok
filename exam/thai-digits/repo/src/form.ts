import { readCount, readPrice } from "./number.ts";

export interface Filled {
  name: string;
  count: string;
  price: string;
}

export interface Item {
  name: string;
  count: number;
  price: number;
}

/** หนึ่งบรรทัดในใบสั่งของ ถ้ากรอกผิดคืนข้อความที่จะบอกคนกรอก */
export function readItem(filled: Filled): Item | string[] {
  const name = filled.name.trim();
  const count = readCount(filled.count);
  const price = readPrice(filled.price);
  const wrong = [
    name ? "" : "ยังไม่ได้กรอกชื่อ",
    count === null ? "กรอกจำนวนผิด" : "",
    price === null ? "กรอกราคาผิด" : "",
  ].filter(Boolean);
  return count === null || price === null || wrong.length > 0 ? wrong : { name, count, price };
}
