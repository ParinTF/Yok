import { listLink, type Choice } from "./links.ts";

/** ปุ่มแชร์ลง LINE ข้อความคือชื่อที่ลูกค้าตั้ง เว้นบรรทัด แล้วตามด้วยลิงก์เต็มของรายการนั้น */
export function lineLink(title: string, choice: Choice): string {
  const text = `${title}\nhttps://shop.example${listLink(choice)}`;
  return `https://line.me/R/share?text=${encodeURIComponent(text)}`;
}
