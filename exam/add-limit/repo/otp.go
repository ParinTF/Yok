// Package otp ส่งรหัสยืนยันทาง SMS
package otp

import "strings"

// Clean ทำเบอร์ที่พิมพ์ต่างกันให้เป็นแบบเดียว เช่น 081-234 5678 กับ 0812345678
// ทุกที่ที่ใช้เบอร์เป็นคีย์หรือเอาไปเทียบต้องผ่านฟังก์ชันนี้ก่อน
func Clean(phone string) string {
	return strings.NewReplacer("-", "", " ", "").Replace(phone)
}

// Codes เก็บรหัสล่าสุดของแต่ละเบอร์
type Codes struct {
	last map[string]string
}

func NewCodes() *Codes { return &Codes{map[string]string{}} }

func (c *Codes) Set(phone, code string) { c.last[Clean(phone)] = code }

func (c *Codes) Check(phone, code string) bool {
	last, sent := c.last[Clean(phone)]
	return sent && last == code
}
