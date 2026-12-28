const THAI = "๐๑๒๓๔๕๖๗๘๙";

/** เลขที่คนพิมพ์ ในแบบที่โปรแกรมอ่านออก */
function plainDigits(text: string): string {
  return text
    .trim()
    .replaceAll(",", "")
    .replace(/[๐-๙]/g, (digit) => String(THAI.indexOf(digit)));
}

/** อ่านจำนวนที่คนพิมพ์ คืน null ถ้าไม่ใช่จำนวนเต็มตั้งแต่ 0 ขึ้นไป */
export function readCount(text: string): number | null {
  const plain = plainDigits(text);
  return /^\d+$/.test(plain) ? Number(plain) : null;
}

/** อ่านราคาที่พิมพ์เป็นบาท คืนเป็นสตางค์ หรือ null ถ้าไม่ใช่ราคา */
export function readPrice(text: string): number | null {
  const plain = plainDigits(text);
  return /^\d+(\.\d{1,2})?$/.test(plain) ? Math.round(Number(plain) * 100) : null;
}
