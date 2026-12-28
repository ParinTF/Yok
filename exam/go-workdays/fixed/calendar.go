// Package delivery คำนวณวันส่งของ
package delivery

import "time"

// Calendar คือวันหยุดของบริษัท นอกจากเสาร์อาทิตย์
//
// วันหยุดนับเป็นวันตามปฏิทินของร้าน เวลาที่ถามมาเป็นกี่โมงก็ได้ ผลต้องเหมือนกันทั้งวัน
type Calendar struct {
	holidays map[string]bool
}

// NewCalendar รับวันหยุดแบบ "2026-12-31"
func NewCalendar(zone *time.Location, days ...string) (*Calendar, error) {
	holidays := map[string]bool{}
	for _, day := range days {
		date, err := time.ParseInLocation(time.DateOnly, day, zone)
		if err != nil {
			return nil, err
		}
		holidays[date.Format(time.DateOnly)] = true
	}
	return &Calendar{holidays}, nil
}

func (c *Calendar) holiday(day time.Time) bool {
	return c.holidays[day.Format(time.DateOnly)]
}

func (c *Calendar) works(day time.Time) bool {
	weekend := day.Weekday() == time.Saturday || day.Weekday() == time.Sunday
	return !weekend && !c.holiday(day)
}

// Due คืนวันส่งของ นับจากวันสั่งไปอีก n วันทำการ เวลาในวันนั้นเท่ากับเวลาที่สั่ง
func (c *Calendar) Due(ordered time.Time, n int) time.Time {
	day := ordered
	for n > 0 {
		day = day.AddDate(0, 0, 1)
		if c.works(day) {
			n--
		}
	}
	return day
}
