// Package ship บอกว่าของจะถูกส่งวันไหน
package ship

import "time"

// Cutoff คือชั่วโมงที่ขนส่งมารับของในวันนั้น สั่งก่อนเวลานี้ได้ส่งวันนั้นเลย ตรงเวลาพอดีถือว่าไม่ทัน
func Cutoff(day time.Time) int {
	if day.Weekday() == time.Saturday {
		return 10
	}
	return 12
}

// Day คืนวันที่ของจะถูกส่ง ขนส่งหยุดวันอาทิตย์
func Day(ordered time.Time) time.Time {
	day := time.Date(ordered.Year(), ordered.Month(), ordered.Day(), 0, 0, 0, 0, ordered.Location())
	if ordered.Hour() >= Cutoff(day) {
		day = day.AddDate(0, 0, 1)
	}
	if day.Weekday() == time.Sunday {
		day = day.AddDate(0, 0, 1)
	}
	return day
}

// Left คืนเวลาที่เหลือก่อนขนส่งจะมารับรอบถัดไป ไว้ขึ้นนับถอยหลังในหน้าเว็บ จึงต้องตรงกับ Day เสมอ
func Left(now time.Time) time.Duration {
	day := Day(now)
	return day.Add(time.Duration(Cutoff(day)) * time.Hour).Sub(now)
}
