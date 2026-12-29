package sales

import (
	"slices"
	"testing"
)

var day = Day{"tea": 5, "ice": 5, "bun": 9, "pie": 5, "egg": 9, "ham": 1, "jam": 5, "oat": 1}

func TestHiddenSameEveryTime(t *testing.T) {
	want := []string{"bun 9", "egg 9", "ice 5", "jam 5", "pie 5", "tea 5", "ham 1", "oat 1"}
	for range 60 {
		if got := Lines(day); !slices.Equal(got, want) {
			t.Fatal(got)
		}
	}
}

func TestHiddenBestIsTheTopLine(t *testing.T) {
	for range 60 {
		if got := Best(day); got != "bun" {
			t.Fatal(got)
		}
	}
	if got := Best(Day{"b": 0, "a": 0}); got != "" && got != "a" {
		t.Fatal(got)
	}
}

func TestHiddenDroppedIsSorted(t *testing.T) {
	for range 60 {
		got := Dropped(day, Day{"egg": 1, "tea": 0})
		if !slices.Equal(got, []string{"bun", "ham", "ice", "jam", "oat", "pie", "tea"}) {
			t.Fatal(got)
		}
	}
}
