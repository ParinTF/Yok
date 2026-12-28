package packing

// Merge รวมของสองกล่องเป็นกล่องใหม่ โดยสองกล่องเดิมไม่เปลี่ยน
func Merge(a, b []string) []string {
	return append(a, b...)
}
