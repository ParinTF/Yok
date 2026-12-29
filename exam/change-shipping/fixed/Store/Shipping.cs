namespace Store;

/// <summary>ค่าส่ง</summary>
public static class Shipping
{
    public const decimal Fee = 30;
    public const decimal FreeFrom = 300;

    /// <summary>ค่าส่งของออเดอร์ goods คือราคาของหลังหักส่วนลดแล้ว</summary>
    public static decimal For(decimal goods) => goods >= FreeFrom ? 0 : Fee;
}
