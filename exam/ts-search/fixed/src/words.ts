/** คำที่ลูกค้าพิมพ์ในแบบที่ใช้ใน regex ได้โดยไม่มีตัวไหนมีความหมายพิเศษ */
export function literal(words: string): string {
  return words.trim().replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}
