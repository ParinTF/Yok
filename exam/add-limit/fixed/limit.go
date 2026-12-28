package otp

import (
	"sync"
	"time"
)

// Limiter จำกัดจำนวนครั้งที่แต่ละเบอร์ขอรหัสได้ในช่วงเวลาหนึ่ง
type Limiter struct {
	max    int
	window time.Duration
	mu     sync.Mutex
	sent   map[string][]time.Time
}

func NewLimiter(max int, window time.Duration) *Limiter {
	return &Limiter{max: max, window: window, sent: map[string][]time.Time{}}
}

// Allow บอกว่าเบอร์นี้ขอรหัสตอนนี้ได้ไหม ถ้าได้จะนับเป็นหนึ่งครั้ง
func (l *Limiter) Allow(phone string, now time.Time) bool {
	l.mu.Lock()
	defer l.mu.Unlock()
	phone = Clean(phone)
	var recent []time.Time
	for _, at := range l.sent[phone] {
		if now.Sub(at) < l.window {
			recent = append(recent, at)
		}
	}
	allowed := len(recent) < l.max
	if allowed {
		recent = append(recent, now)
	}
	l.sent[phone] = recent
	return allowed
}
