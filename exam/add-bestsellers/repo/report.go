package shop

// Total คือยอดขายรวมเป็นสตางค์
func Total(bills []Bill) int {
	total := 0
	for _, bill := range bills {
		if bill.Voided {
			continue
		}
		for _, item := range bill.Items {
			total += item.Qty * item.Price
		}
	}
	return total
}
