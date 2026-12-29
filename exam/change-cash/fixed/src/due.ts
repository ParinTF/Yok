export type Way = "cash" | "transfer";

const STEP = 25;

/** ยอดที่เก็บจริง เป็นสตางค์ เงินสดปัดลงเป็นขั้นละ 25 สตางค์ โอนเก็บตามจริง */
export function due(amount: number, way: Way): number {
  return way === "cash" ? Math.floor(amount / STEP) * STEP : amount;
}
