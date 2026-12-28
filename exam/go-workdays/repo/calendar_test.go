package delivery

import (
	"testing"
	"time"
)

func TestDueSkipsTheWeekend(t *testing.T) {
	calendar, _ := NewCalendar(time.UTC)
	friday := time.Date(2026, 12, 4, 10, 0, 0, 0, time.UTC)
	if got := calendar.Due(friday, 1).Format(time.DateOnly); got != "2026-12-07" {
		t.Fatal(got)
	}
}

func TestDueSkipsHolidays(t *testing.T) {
	calendar, _ := NewCalendar(time.UTC, "2026-12-31")
	wednesday := time.Date(2026, 12, 30, 0, 0, 0, 0, time.UTC)
	if got := calendar.Due(wednesday, 1).Format(time.DateOnly); got != "2027-01-01" {
		t.Fatal(got)
	}
}

func TestOpen(t *testing.T) {
	calendar, _ := NewCalendar(time.UTC, "2026-12-31")
	if !calendar.Open(time.Date(2026, 12, 30, 9, 0, 0, 0, time.UTC)) {
		t.Fatal("ควรเปิด")
	}
	if calendar.Open(time.Date(2026, 12, 31, 9, 0, 0, 0, time.UTC)) {
		t.Fatal("วันหยุดไม่ควรเปิด")
	}
}

func TestBadHoliday(t *testing.T) {
	if _, err := NewCalendar(time.UTC, "31/12/2026"); err == nil {
		t.Fatal("ควรบอกว่าผิดรูปแบบ")
	}
}
