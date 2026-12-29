export type Way = "cash" | "transfer";

/** ยอดที่เก็บจริง เป็นสตางค์ เงินสดปัดขึ้นเป็นเต็มบาท โอนเก็บตามจริง */
export function due(amount: number, way: Way): number {
  return way === "cash" ? Math.ceil(amount / 100) * 100 : amount;
}
