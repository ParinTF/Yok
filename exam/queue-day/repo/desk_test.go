package queue

import (
	"testing"
	"time"
)

func TestOneDay(t *testing.T) {
	desk, now := NewDesk(), time.Date(2026, 12, 28, 9, 0, 0, 0, time.UTC)
	if first, second := desk.Take("A", now), desk.Take("A", now); first != "A001" || second != "A002" {
		t.Fatal(first, second)
	}
	if other := desk.Take("B", now); other != "B001" {
		t.Fatal(other)
	}
	if called, left := desk.Call("A", now), desk.Waiting("A", now); called != "A001" || left != 1 {
		t.Fatal(called, left)
	}
}
