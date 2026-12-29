namespace Dining;

/// <summary>ลูกค้าที่มาด้วยกันหนึ่งกลุ่ม</summary>
public static class Party
{
    public const int Most = 20;

    /// <summary>จำนวนคนต้องเป็น 1 ถึง 20 ทุกที่ที่รับจำนวนคนเข้ามาต้องเรียกตัวนี้ก่อน</summary>
    public static int Check(int guests) =>
        guests is >= 1 and <= Most
            ? guests
            : throw new ArgumentOutOfRangeException(nameof(guests), guests, $"ต้องมี 1 ถึง {Most} คน");
}
