package packing

import (
	"slices"
	"testing"
)

func order() []string { return []string{"a", "b", "c", "d", "e"} }

func TestHiddenGiftStaysInItsBox(t *testing.T) {
	items := order()
	boxes := Split(items, 3)
	AddGift(boxes[0], "gift")
	if !slices.Equal(boxes[1], []string{"d", "e"}) || !slices.Equal(items, order()) {
		t.Fatal(boxes, items)
	}
}

func TestHiddenSwapStaysInItsBox(t *testing.T) {
	items := order()
	boxes := Split(items, 3)
	Swap(boxes[1], "d", "new")
	Swap(boxes[0], "a", "new")
	if !slices.Equal(items, order()) || !slices.Equal(boxes[1], []string{"new", "e"}) {
		t.Fatal(boxes, items)
	}
}

func TestHiddenMergeChangesNothing(t *testing.T) {
	shelf := order()
	Merge(shelf[:2], []string{"x", "y"})
	if !slices.Equal(shelf, order()) {
		t.Fatal(shelf)
	}
	box := append(make([]string, 0, 10), "a")
	first, second := Merge(box, []string{"b"}), Merge(box, []string{"c"})
	if first[1] != "b" || second[1] != "c" {
		t.Fatal(first, second)
	}
	alone := Merge(box, nil)
	alone[0] = "z"
	if box[0] != "a" {
		t.Fatal(box)
	}
}

func TestHiddenSizes(t *testing.T) {
	if boxes := Split(order(), 5); len(boxes) != 1 || len(boxes[0]) != 5 {
		t.Fatal(boxes)
	}
}
