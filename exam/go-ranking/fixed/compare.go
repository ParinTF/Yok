package sales

import "slices"

// Dropped คือสินค้าที่วันก่อนขายได้แต่วันนี้ขายไม่ได้เลย เรียงตามชื่อ
func Dropped(before, today Day) []string {
	var names []string
	for name, sold := range before {
		if sold > 0 && today[name] == 0 {
			names = append(names, name)
		}
	}
	slices.Sort(names)
	return names
}

// Best คือสินค้าที่ขายดีที่สุดของวัน เป็นตัวเดียวกับที่อยู่บนสุดของรายงาน ว่างถ้าไม่ได้ขายอะไร
func Best(day Day) string {
	if len(day) == 0 {
		return ""
	}
	return ranked(day)[0]
}
