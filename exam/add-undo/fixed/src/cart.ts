export type Line = { sku: string; price: number; qty: number };

const REMEMBERED = 10;

/** ตะกร้าของลูกค้าหนึ่งคน ราคาเป็นสตางค์ ของเรียงตามลำดับที่ใส่ครั้งแรก */
export class Cart {
  #lines: Line[] = [];
  #before: Line[][] = [];

  /** ใส่ของ ถ้ามีอยู่แล้วบวกจำนวนเข้าไป */
  add(sku: string, price: number, qty = 1): void {
    this.#remember();
    const line = this.#lines.find((one) => one.sku === sku);
    if (line) line.qty += qty;
    else this.#lines.push({ sku, price, qty });
  }

  remove(sku: string): void {
    this.#remember();
    this.#lines = this.#lines.filter((line) => line.sku !== sku);
  }

  clear(): void {
    this.#remember();
    this.#lines = [];
  }

  /** ย้อนการแก้ครั้งล่าสุด คืน false ถ้าไม่มีอะไรให้ย้อน จำไว้แค่ 10 ครั้ง */
  undo(): boolean {
    const before = this.#before.pop();
    if (!before) return false;
    this.#lines = before;
    return true;
  }

  /** สำเนาของในตะกร้า คนที่เอาไปแก้ต่อต้องไม่ทำให้ตะกร้าเปลี่ยน */
  lines(): Line[] {
    return this.#lines.map((line) => ({ ...line }));
  }

  total(): number {
    return this.#lines.reduce((sum, line) => sum + line.price * line.qty, 0);
  }

  #remember(): void {
    this.#before.push(this.lines());
    if (this.#before.length > REMEMBERED) this.#before.shift();
  }
}
