namespace Shop;

/// <summary>คิดราคาสินค้า</summary>
public static class Pricing
{
    private const decimal VatRate = 0.07m;
    private const int BulkQty = 10;
    private const decimal BulkDiscount = 0.10m;

    /// <summary>ราคารวมก่อน VAT ซื้อตั้งแต่ 10 ชิ้นขึ้นไปลด 10%</summary>
    public static decimal Subtotal(decimal unitPrice, int qty)
    {
        var total = unitPrice * qty;
        if (qty >= BulkQty)
        {
            total *= 1 - BulkDiscount;
        }
        return total;
    }

    /// <summary>ราคาสุทธิรวม VAT ปัดเป็นสตางค์</summary>
    public static decimal TotalWithVat(decimal unitPrice, int qty) =>
        Math.Round(Subtotal(unitPrice, qty) * (1 + VatRate), 2, MidpointRounding.AwayFromZero);
}
