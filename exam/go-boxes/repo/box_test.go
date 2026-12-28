package packing

import (
	"slices"
	"testing"
)

func TestSplit(t *testing.T) {
	boxes := Split([]string{"a", "b", "c", "d", "e"}, 2)
	if len(boxes) != 3 || !slices.Equal(boxes[2], []string{"e"}) {
		t.Fatal(boxes)
	}
}

func TestGiftGoesLast(t *testing.T) {
	if box := AddGift([]string{"a"}, "gift"); !slices.Equal(box, []string{"a", "gift"}) {
		t.Fatal(box)
	}
}

func TestMerge(t *testing.T) {
	if box := Merge([]string{"a"}, []string{"b"}); !slices.Equal(box, []string{"a", "b"}) {
		t.Fatal(box)
	}
}
