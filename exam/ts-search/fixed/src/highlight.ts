import { literal } from "./words.ts";

/** ชื่อที่ตัดเป็นท่อนๆ ท่อนที่ตรงกับคำค้นมี found เป็น true หน้าเว็บเอาไปทำตัวหนา ต่อกันแล้วต้องได้ชื่อเดิม */
export function highlight(name: string, words: string): { text: string; found: boolean }[] {
  if (!words.trim()) return [{ text: name, found: false }];
  return name
    .split(new RegExp(`(${literal(words)})`, "i"))
    .map((text, place) => ({ text, found: place % 2 === 1 }))
    .filter((part) => part.text !== "");
}
