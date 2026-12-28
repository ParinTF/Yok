/** ลิงก์ของหน้ารายการสินค้า เปิดลิงก์แล้วต้องได้สิ่งที่ลูกค้าเลือกไว้ครบ ตรงตามที่พิมพ์ทุกตัวอักษร */

export interface Choice {
  words: string;
  brands: string[];
  page: number;
}

export function listLink(choice: Choice): string {
  const query = new URLSearchParams({ q: choice.words });
  for (const brand of choice.brands) query.append("brand", brand);
  if (choice.page > 1) query.set("page", String(choice.page));
  return `/products?${query}`;
}

/** อ่านกลับจากลิงก์ที่ listLink ทำไว้ */
export function readChoice(link: string): Choice {
  const query = new URL(link, "https://shop.example").searchParams;
  return {
    words: query.get("q") ?? "",
    brands: query.getAll("brand"),
    page: Number(query.get("page") ?? 1),
  };
}
