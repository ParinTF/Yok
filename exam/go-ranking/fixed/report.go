// Package sales ทำรายงานยอดขาย รายงานของข้อมูลชุดเดียวกันต้องออกมาเหมือนกันทุกครั้งที่พิมพ์
package sales

import (
	"fmt"
	"maps"
	"slices"
)

// Day คือสินค้าแต่ละอย่างขายไปกี่ชิ้นในวันหนึ่ง
type Day map[string]int

// ranked คือชื่อสินค้า ขายได้มากอยู่ก่อน ถ้าเท่ากันเรียงตามชื่อ
func ranked(day Day) []string {
	names := slices.Sorted(maps.Keys(day))
	slices.SortStableFunc(names, func(a, b string) int { return day[b] - day[a] })
	return names
}

// Lines คือรายงานทีละบรรทัด ขายได้มากอยู่บน ถ้าเท่ากันเรียงตามชื่อ
func Lines(day Day) []string {
	names := ranked(day)
	lines := make([]string, len(names))
	for i, name := range names {
		lines[i] = fmt.Sprintf("%s %d", name, day[name])
	}
	return lines
}
