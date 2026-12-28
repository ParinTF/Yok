/** แสดงสตางค์เป็นบาท เช่น 125050 เป็น 1,250.50 */
export function showBaht(satang: number): string {
  return (satang / 100).toLocaleString("en-US", { minimumFractionDigits: 2 });
}
