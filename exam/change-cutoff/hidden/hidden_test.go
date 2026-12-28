package ship

import (
	"testing"
	"time"
)

func moment(day, hour, minute int) time.Time {
	return time.Date(2026, 3, day, hour, minute, 0, 0, time.UTC) // วันที่ 2 คือวันจันทร์
}

func TestHiddenDay(t *testing.T) {
	for _, one := range []struct{ day, hour, minute, want int }{
		{2, 11, 59, 2},
		{2, 12, 0, 3},
		{6, 12, 0, 7}, // ศุกร์ไม่ทัน ส่งวันเสาร์
		{7, 9, 59, 7},
		{7, 10, 0, 9}, // เสาร์ไม่ทัน ข้ามไปวันจันทร์
		{7, 11, 0, 9},
		{8, 9, 0, 9},
	} {
		if got := Day(moment(one.day, one.hour, one.minute)); !got.Equal(moment(one.want, 0, 0)) {
			t.Errorf("สั่งวันที่ %d เวลา %d:%02d ได้ %v", one.day, one.hour, one.minute, got)
		}
	}
}

func TestHiddenLeft(t *testing.T) {
	for _, one := range []struct{ day, hour, left int }{
		{2, 11, 1},
		{2, 14, 22},
		{6, 13, 21}, // รอบถัดไปคือ 10 โมงวันเสาร์
		{7, 9, 1},
		{7, 10, 50},
		{8, 10, 26},
	} {
		if got := Left(moment(one.day, one.hour, 0)); got != time.Duration(one.left)*time.Hour {
			t.Errorf("วันที่ %d เวลา %d:00 เหลือ %v", one.day, one.hour, got)
		}
	}
}
