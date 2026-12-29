package shop

import "testing"

func TestTotal(t *testing.T) {
	bills := []Bill{
		{Items: []Item{{"tea", 2, 2500}, {"ice", 1, 1000}}},
		{Items: []Item{{"tea", 9, 2500}}, Voided: true},
	}
	if got := Total(bills); got != 6000 {
		t.Fatal(got)
	}
}
