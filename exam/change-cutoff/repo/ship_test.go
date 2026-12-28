package ship

import (
	"testing"
	"time"
)

func at(text string) time.Time {
	when, err := time.Parse("2006-01-02 15:04", text)
	if err != nil {
		panic(err)
	}
	return when
}

func TestDay(t *testing.T) {
	for ordered, want := range map[string]string{
		"2026-03-02 09:00": "2026-03-02", // วันจันทร์
		"2026-03-02 14:59": "2026-03-02",
		"2026-03-02 15:00": "2026-03-03",
		"2026-03-07 16:00": "2026-03-09", // เย็นวันเสาร์ ต้องข้ามวันอาทิตย์
	} {
		if got := Day(at(ordered)).Format(time.DateOnly); got != want {
			t.Errorf("สั่ง %s ได้ส่ง %s ควรเป็น %s", ordered, got, want)
		}
	}
}

func TestLeft(t *testing.T) {
	if left := Left(at("2026-03-02 13:30")); left != 90*time.Minute {
		t.Error(left)
	}
	if left := Left(at("2026-03-08 15:00")); left != 24*time.Hour { // วันอาทิตย์
		t.Error(left)
	}
}
