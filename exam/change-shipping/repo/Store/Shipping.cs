namespace Store;

/// <summary>ค่าส่ง</summary>
public static class Shipping
{
    public const decimal Fee = 40;

    /// <summary>ค่าส่งของออเดอร์ goods คือราคาของหลังหักส่วนลดแล้ว</summary>
    public static decimal For(decimal goods) => goods >= 500 ? 0 : Fee;
}
