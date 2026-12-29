// Package shop เก็บบิลของร้านและทำรายงาน
package shop

import "strings"

// Item คือของหนึ่งบรรทัดในบิล ราคาต่อชิ้นเป็นสตางค์
type Item struct {
	Name  string
	Qty   int
	Price int
}

// Bill คือบิลหนึ่งใบ บิลที่ Voided คือยกเลิกแล้ว ต้องไม่ถูกนับในรายงานไหนเลย
type Bill struct {
	Items  []Item
	Voided bool
}

// Name ทำชื่อที่แคชเชียร์พิมพ์ต่างกันให้เป็นแบบเดียว เช่น " Iced  Tea" กับ "iced tea" ทุกรายงานใช้ชื่อแบบนี้
func Name(typed string) string {
	return strings.ToLower(strings.Join(strings.Fields(typed), " "))
}
