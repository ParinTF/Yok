package delivery

import "time"

// Open บอกว่าตอนนี้ออฟฟิศเปิดไหม เปิดแปดโมงเช้าถึงห้าโมงเย็นของวันทำการ วันก่อนวันหยุดเปิดหกโมงเช้า
func (c *Calendar) Open(now time.Time) bool {
	today := now.Truncate(24 * time.Hour)
	opens := 8
	if c.holidays[today.AddDate(0, 0, 1)] {
		opens = 6
	}
	return c.works(today) && now.Hour() >= opens && now.Hour() < 17
}
