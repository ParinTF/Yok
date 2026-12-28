/** ปัดเป็นสตางค์เต็ม ครึ่งสตางค์ปัดออกจากศูนย์ */
export function whole(amount: number): number {
  return Math.sign(amount) * Math.round(Math.abs(amount));
}

/**
 * เงินทุกจำนวนเป็นสตางค์เต็ม ไม่มีทศนิยม ครึ่งสตางค์ปัดออกจากศูนย์
 * ยอดคืนเงินจึงเท่ากับยอดที่จ่ายเสมอ ต่างกันแค่เครื่องหมายลบ
 */
export function percent(amount: number, rate: number): number {
  return whole((amount * rate) / 100);
}
