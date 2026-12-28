// Package queue แจกบัตรคิวหน้าเคาน์เตอร์
package queue

import (
	"fmt"
	"time"
)

// Desk ออกบัตรแยกตามประเภท เช่น A คือฝาก B คือถอน
type Desk struct {
	day    string
	given  map[string]int
	called map[string]int
}

func NewDesk() *Desk {
	return &Desk{given: map[string]int{}, called: map[string]int{}}
}

// open เริ่มนับใหม่ทุกอย่างเมื่อขึ้นวันใหม่
func (d *Desk) open(now time.Time) {
	if day := now.Format(time.DateOnly); day != d.day {
		d.day = day
		clear(d.given)
		clear(d.called)
	}
}

// Take ออกบัตรใบถัดไป เช่น A001
func (d *Desk) Take(kind string, now time.Time) string {
	d.open(now)
	d.given[kind]++
	return ticket(kind, d.given[kind])
}

// Call เรียกคนถัดไป คืนข้อความว่างถ้าไม่มีใครรอ
func (d *Desk) Call(kind string, now time.Time) string {
	if d.Waiting(kind, now) == 0 {
		return ""
	}
	d.called[kind]++
	return ticket(kind, d.called[kind])
}

// Waiting คือจำนวนคนที่ยังไม่ถูกเรียก
func (d *Desk) Waiting(kind string, now time.Time) int {
	d.open(now)
	return d.given[kind] - d.called[kind]
}

func ticket(kind string, number int) string {
	return fmt.Sprintf("%s%03d", kind, number)
}
