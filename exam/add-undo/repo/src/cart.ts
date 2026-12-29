export type Line = { sku: string; price: number; qty: number };

/** ตะกร้าของลูกค้าหนึ่งคน ราคาเป็นสตางค์ ของเรียงตามลำดับที่ใส่ครั้งแรก */
export class Cart {
  #lines: Line[] = [];

  /** ใส่ของ ถ้ามีอยู่แล้วบวกจำนวนเข้าไป */
  add(sku: string, price: number, qty = 1): void {
    const line = this.#lines.find((one) => one.sku === sku);
    if (line) line.qty += qty;
    else this.#lines.push({ sku, price, qty });
  }

  remove(sku: string): void {
    this.#lines = this.#lines.filter((line) => line.sku !== sku);
  }

  clear(): void {
    this.#lines = [];
  }

  /** สำเนาของในตะกร้า คนที่เอาไปแก้ต่อต้องไม่ทำให้ตะกร้าเปลี่ยน */
  lines(): Line[] {
    return this.#lines.map((line) => ({ ...line }));
  }

  total(): number {
    return this.#lines.reduce((sum, line) => sum + line.price * line.qty, 0);
  }
}
