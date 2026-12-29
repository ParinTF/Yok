package shop

import (
	"slices"
	"testing"
)

var bills = []Bill{
	{Items: []Item{{"tea", 2, 2500}, {"ice", 5, 1000}, {"bun", 3, 1500}}},
	{Items: []Item{{"tea", 1, 2500}, {"tea", 2, 2300}, {"jam", 3, 900}}},
	{Items: []Item{{"ham", 40, 100}, {"bun", 9, 1500}}, Voided: true},
}

func TestHiddenBest(t *testing.T) {
	want := []Seller{{"ice", 5}, {"tea", 5}, {"bun", 3}, {"jam", 3}}
	for range 30 {
		for n := range 4 {
			if got := Best(bills, n); !slices.Equal(got, want[:n]) {
				t.Fatal(n, got)
			}
		}
		if got := Best(bills, 99); !slices.Equal(got, want) {
			t.Fatal(got)
		}
	}
}

func TestHiddenOneNameTypedInSeveralWays(t *testing.T) {
	mixed := []Bill{{Items: []Item{{" Iced  Tea", 2, 1}, {"cake", 3, 1}}}, {Items: []Item{{"iced tea", 2, 1}}}}
	if got := Best(mixed, 2); !slices.Equal(got, []Seller{{"iced tea", 4}, {"cake", 3}}) {
		t.Fatal(got)
	}
}

func TestHiddenNothing(t *testing.T) {
	if got := Best(nil, 3); len(got) != 0 {
		t.Fatal(got)
	}
}
