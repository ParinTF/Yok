package shop

import (
	"cmp"
	"slices"
)

// Seller คือสินค้าหนึ่งอย่างกับจำนวนที่ขายได้
type Seller struct {
	Name string
	Qty  int
}

// Best คือสินค้าที่ขายได้หลายชิ้นที่สุด n อันดับแรก ถ้าเท่ากันเรียงตามชื่อ
func Best(bills []Bill, n int) []Seller {
	sold := map[string]int{}
	for _, bill := range bills {
		if bill.Voided {
			continue
		}
		for _, item := range bill.Items {
			sold[Name(item.Name)] += item.Qty
		}
	}
	sellers := make([]Seller, 0, len(sold))
	for name, qty := range sold {
		sellers = append(sellers, Seller{name, qty})
	}
	slices.SortFunc(sellers, func(a, b Seller) int {
		return cmp.Or(cmp.Compare(b.Qty, a.Qty), cmp.Compare(a.Name, b.Name))
	})
	return sellers[:min(max(n, 0), len(sellers))]
}
