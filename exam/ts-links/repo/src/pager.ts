import { listLink, type Choice } from "./links.ts";

/** ลิงก์ของหน้าก่อนกับหน้าถัดไป ไม่มีให้ไปต่อก็เป็น null */
export function pager(choice: Choice, pages: number) {
  const go = (page: number) => (page >= 1 && page <= pages ? listLink({ ...choice, page }) : null);
  return { back: go(choice.page - 1), next: go(choice.page + 1) };
}
