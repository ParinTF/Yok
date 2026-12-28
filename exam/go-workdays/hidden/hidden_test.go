package delivery

import (
	"testing"
	"time"
)

var bangkok = time.FixedZone("ICT", 7*3600)

func thai(t *testing.T, days ...string) *Calendar {
	calendar, err := NewCalendar(bangkok, days...)
	if err != nil {
		t.Fatal(err)
	}
	return calendar
}

func TestHiddenAnyTimeOfTheDay(t *testing.T) {
	calendar := thai(t, "2026-01-02")
	for _, hour := range []int{0, 5, 6, 7, 14, 23} {
		thursday := time.Date(2026, 1, 1, hour, 30, 0, 0, bangkok)
		due := calendar.Due(thursday, 1)
		if due.Format(time.DateTime) != time.Date(2026, 1, 5, hour, 30, 0, 0, bangkok).Format(time.DateTime) {
			t.Errorf("สั่ง %d นาฬิกา ได้ %s", hour, due)
		}
	}
}

func TestHiddenOpenEarlyInTheMorning(t *testing.T) {
	calendar := thai(t, "2026-01-02")
	at := func(day, hour int) bool { return calendar.Open(time.Date(2026, 1, day, hour, 15, 0, 0, bangkok)) }
	if !at(1, 6) || !at(1, 9) || at(1, 5) || at(1, 17) {
		t.Error("วันก่อนวันหยุดต้องเปิดหกโมงถึงห้าโมงเย็น")
	}
	if at(2, 6) || at(2, 9) || at(2, 16) {
		t.Error("วันหยุดต้องไม่เปิด")
	}
	if at(5, 7) || !at(5, 8) {
		t.Error("วันธรรมดาเปิดแปดโมง")
	}
}

func TestHiddenSameZoneByAnotherName(t *testing.T) {
	calendar := thai(t, "2026-01-02")
	other := time.FixedZone("Asia/Bangkok", 7*3600)
	if due := calendar.Due(time.Date(2026, 1, 1, 14, 0, 0, 0, other), 1); due.Day() != 5 {
		t.Error(due)
	}
}
