import { literal } from "./words.ts";

export type Product = { name: string; price: number };

/** สินค้าที่มีคำนี้อยู่ในชื่อ ตัวพิมพ์เล็กใหญ่ถือว่าเหมือนกัน คำที่ลูกค้าพิมพ์มาเป็นข้อความธรรมดาเสมอ */
export function search(products: Product[], words: string): Product[] {
  const wanted = new RegExp(literal(words), "i");
  return products.filter((product) => wanted.test(product.name));
}
