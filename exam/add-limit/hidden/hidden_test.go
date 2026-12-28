package otp

import (
	"sync"
	"sync/atomic"
	"testing"
	"time"
)

var noon = time.Date(2026, 3, 5, 12, 0, 0, 0, time.UTC)

func asks(t *testing.T, limiter *Limiter, phone string, seconds int, want bool) {
	t.Helper()
	if got := limiter.Allow(phone, noon.Add(time.Duration(seconds)*time.Second)); got != want {
		t.Errorf("%s วินาทีที่ %d ได้ %v", phone, seconds, got)
	}
}

func TestHiddenAnyWindow(t *testing.T) {
	limiter := NewLimiter(2, time.Minute)
	asks(t, limiter, "0811111111", 0, true)
	asks(t, limiter, "0811111111", 50, true)
	asks(t, limiter, "0811111111", 59, false)
	asks(t, limiter, "0811111111", 60, true) // ครั้งแรกพ้นช่วงพอดี
	asks(t, limiter, "0811111111", 61, false) // ยังมีวินาทีที่ 50 กับ 60 อยู่
	asks(t, limiter, "0811111111", 110, true)
}

func TestHiddenRefusedOnesDoNotCount(t *testing.T) {
	limiter := NewLimiter(1, time.Minute)
	asks(t, limiter, "0811111111", 0, true)
	for second := 1; second < 60; second++ {
		asks(t, limiter, "0811111111", second, false)
	}
	asks(t, limiter, "0811111111", 60, true)
}

func TestHiddenPhones(t *testing.T) {
	limiter := NewLimiter(1, time.Minute)
	asks(t, limiter, "081-111-1111", 0, true)
	asks(t, limiter, "0811111111", 1, false)
	asks(t, limiter, "081 111 1111", 2, false)
	asks(t, limiter, "0822222222", 3, true)
}

func TestHiddenManyAtOnce(t *testing.T) {
	limiter := NewLimiter(10, time.Minute)
	var allowed atomic.Int32
	var wait sync.WaitGroup
	for range 500 {
		wait.Add(1)
		go func() {
			defer wait.Done()
			if limiter.Allow("0811111111", noon) {
				allowed.Add(1)
			}
		}()
	}
	wait.Wait()
	if allowed.Load() != 10 {
		t.Error(allowed.Load())
	}
}
