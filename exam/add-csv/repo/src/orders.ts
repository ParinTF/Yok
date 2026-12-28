export interface Order {
  id: string;
  customer: string;
  total: number; // สตางค์
}

/** ยอดรวมของทุกออเดอร์ เป็นสตางค์ */
export function sum(orders: Order[]): number {
  return orders.reduce((total, order) => total + order.total, 0);
}
