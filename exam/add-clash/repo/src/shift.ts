export interface Shift {
  id: string;
  person: string;
  day: string; // วันที่เข้ากะ เช่น 2026-12-28
  start: string; // เช่น 22:00
  end: string; // ไม่มากกว่าเวลาเข้า แปลว่าเลิกในวันถัดไป
}

const DAY = 24 * 60;

/** เวลาเข้ากับเวลาเลิก เป็นนาทีที่เทียบกันข้ามวันได้ */
export function span(shift: Shift): [number, number] {
  const begin = minutes(shift.day, shift.start);
  const end = minutes(shift.day, shift.end);
  return [begin, end > begin ? end : end + DAY];
}

/** ชั่วโมงทำงานรวมของคนหนึ่ง */
export function hours(shifts: Shift[], person: string): number {
  const mine = shifts.filter((shift) => shift.person === person).map(span);
  return mine.reduce((sum, [begin, end]) => sum + end - begin, 0) / 60;
}

function minutes(day: string, time: string): number {
  return Date.parse(`${day}T${time}:00Z`) / 60_000;
}
