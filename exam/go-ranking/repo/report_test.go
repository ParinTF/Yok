package sales

import (
	"slices"
	"testing"
)

func TestTheMostIsOnTop(t *testing.T) {
	got := Lines(Day{"tea": 3, "milk": 12, "ice": 7})
	if !slices.Equal(got, []string{"milk 12", "ice 7", "tea 3"}) {
		t.Fatal(got)
	}
}

func TestComparing(t *testing.T) {
	if got := Dropped(Day{"tea": 3, "ice": 1}, Day{"ice": 2}); !slices.Equal(got, []string{"tea"}) {
		t.Fatal(got)
	}
	if got := Best(Day{"tea": 3, "ice": 1}); got != "tea" {
		t.Fatal(got)
	}
	if got := Best(Day{}); got != "" {
		t.Fatal(got)
	}
}
