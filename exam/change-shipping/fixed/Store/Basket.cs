namespace Store;

/// <summary>ข้อความในหน้าตะกร้า ต้องตรงกับที่จะเก็บเงินจริง</summary>
public static class Basket
{
    /// <summary>ชวนให้ซื้อเพิ่มจนได้ส่งฟรี ว่างถ้าได้แล้ว</summary>
    public static string Nudge(decimal goods) =>
        goods >= Shipping.FreeFrom ? "" : $"ซื้ออีก {Shipping.FreeFrom - goods:0.##} บาท ส่งฟรี";

    /// <summary>ยอดที่ต้องจ่าย รวมค่าส่ง</summary>
    public static string Total(decimal goods) => $"รวม {goods + Shipping.For(goods):0.00} บาท";
}
