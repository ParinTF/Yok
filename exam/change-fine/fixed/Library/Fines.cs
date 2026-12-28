namespace Library;

/// <summary>ค่าปรับคืนหนังสือช้า</summary>
public static class Fines
{
    public const int PerDay = 5;
    public const int PerDayLater = 10;
    public const int FirstDays = 3; // กี่วันแรกที่ยังคิดอัตราต่ำ
    public const int Most = 100;

    /// <summary>ค่าปรับเป็นบาทเมื่อช้าไปกี่วัน ไม่เกินเพดาน คืนก่อนกำหนดไม่ต้องเสีย</summary>
    public static int For(int daysLate)
    {
        var first = Math.Min(daysLate, FirstDays);
        return Math.Clamp(first * PerDay + (daysLate - first) * PerDayLater, 0, Most);
    }
}
