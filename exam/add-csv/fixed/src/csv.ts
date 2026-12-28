import type { Order } from "./orders.ts";

/** ไฟล์ CSV ที่เปิดใน Excel ได้เลย */
export function toCsv(orders: Order[]): string {
  const rows = orders.map((order) => [order.id, order.customer, (order.total / 100).toFixed(2)]);
  const lines = [["เลขที่", "ลูกค้า", "ยอด"], ...rows].map((row) => `${row.map(cell).join(",")}\r\n`);
  return `\uFEFF${lines.join("")}`;
}

function cell(text: string): string {
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}
