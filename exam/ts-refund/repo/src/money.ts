/**
 * เงินทุกจำนวนเป็นสตางค์เต็ม ไม่มีทศนิยม ครึ่งสตางค์ปัดออกจากศูนย์
 * ยอดคืนเงินจึงเท่ากับยอดที่จ่ายเสมอ ต่างกันแค่เครื่องหมายลบ
 */
export function percent(amount: number, rate: number): number {
  return Math.round((amount * rate) / 100);
}
