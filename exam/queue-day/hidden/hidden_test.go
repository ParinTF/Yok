package queue

import (
	"testing"
	"time"
)

var day = time.Date(2026, 12, 28, 9, 0, 0, 0, time.UTC)

func busy() *Desk {
	desk := NewDesk()
	for range 3 {
		desk.Take("A", day)
	}
	desk.Take("B", day)
	desk.Call("A", day)
	return desk
}

func TestHiddenNewDay(t *testing.T) {
	desk, next := busy(), day.AddDate(0, 0, 1)
	if got := desk.Take("A", next); got != "A001" {
		t.Fatal(got)
	}
	if left := desk.Waiting("A", next); left != 1 {
		t.Fatal(left)
	}
	if got := desk.Call("A", next); got != "A001" {
		t.Fatal(got)
	}
	if got := desk.Call("A", next); got != "" {
		t.Fatal(got)
	}
}

func TestHiddenNobodyWaitsOvernight(t *testing.T) {
	desk, next := busy(), day.AddDate(0, 0, 1)
	if a, b := desk.Waiting("A", next), desk.Waiting("B", next); a != 0 || b != 0 {
		t.Fatal(a, b)
	}
	if got := busy().Call("B", next); got != "" {
		t.Fatal(got)
	}
	desk.Take("B", next)
	if a, b := desk.Take("A", next), desk.Take("B", next); a != "A001" || b != "B002" {
		t.Fatal(a, b)
	}
}

func TestHiddenSameDateNextMonth(t *testing.T) {
	if got := busy().Take("A", day.AddDate(0, 1, 0)); got != "A001" {
		t.Fatal(got)
	}
	if got := busy().Take("A", day.AddDate(1, 0, 0)); got != "A001" {
		t.Fatal(got)
	}
}

func TestHiddenLaterTheSameDay(t *testing.T) {
	desk, later := busy(), day.Add(8*time.Hour)
	if got, left := desk.Take("A", later), desk.Waiting("A", later); got != "A004" || left != 3 {
		t.Fatal(got, left)
	}
}
