package otp

import "testing"

func TestCheck(t *testing.T) {
	codes := NewCodes()
	codes.Set("081-234-5678", "1234")
	if !codes.Check("0812345678", "1234") || codes.Check("0812345678", "9999") || codes.Check("0899999999", "") {
		t.Fatal("ตรวจรหัสผิด")
	}
}
