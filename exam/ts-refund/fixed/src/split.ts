import { whole } from "./money.ts";

/** หารบิลให้หลายคน ทุกคนจ่ายเท่ากัน เศษไปอยู่ที่คนสุดท้าย ใช้กับบิลคืนเงินได้ด้วย */
export function split(total: number, people: number): number[] {
  const each = whole(total / people);
  const shares = Array<number>(people).fill(each);
  shares[people - 1] = total - each * (people - 1);
  return shares;
}
