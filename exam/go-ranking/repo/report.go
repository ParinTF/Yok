// Package sales ทำรายงานยอดขาย รายงานของข้อมูลชุดเดียวกันต้องออกมาเหมือนกันทุกครั้งที่พิมพ์
package sales

import (
	"fmt"
	"sort"
)

// Day คือสินค้าแต่ละอย่างขายไปกี่ชิ้นในวันหนึ่ง
type Day map[string]int

// Lines คือรายงานทีละบรรทัด ขายได้มากอยู่บน ถ้าเท่ากันเรียงตามชื่อ
func Lines(day Day) []string {
	names := make([]string, 0, len(day))
	for name := range day {
		names = append(names, name)
	}
	sort.Slice(names, func(i, j int) bool { return day[names[i]] > day[names[j]] })
	lines := make([]string, len(names))
	for i, name := range names {
		lines[i] = fmt.Sprintf("%s %d", name, day[name])
	}
	return lines
}
