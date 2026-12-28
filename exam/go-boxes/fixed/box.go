// Package packing จัดของในออเดอร์ลงกล่อง
package packing

import "slices"

// Split แบ่งของใส่กล่องละไม่เกิน size ชิ้น ตามลำดับเดิม
//
// กล่องแต่ละใบไม่เกี่ยวกัน ทำอะไรกับกล่องหนึ่งแล้ว กล่องอื่นกับรายการที่ส่งมาต้องเหมือนเดิม
func Split(items []string, size int) [][]string {
	var boxes [][]string
	for len(items) > size {
		boxes = append(boxes, slices.Clone(items[:size]))
		items = items[size:]
	}
	return append(boxes, slices.Clone(items))
}

// AddGift ใส่ของแถมเพิ่มในกล่อง
func AddGift(box []string, gift string) []string {
	return append(box, gift)
}

// Swap เปลี่ยนของชิ้นที่ชำรุดในกล่องเป็นชิ้นใหม่
func Swap(box []string, broken, good string) {
	for i, item := range box {
		if item == broken {
			box[i] = good
			return
		}
	}
}
