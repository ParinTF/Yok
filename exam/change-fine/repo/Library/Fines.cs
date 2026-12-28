namespace Library;

/// <summary>ค่าปรับคืนหนังสือช้า</summary>
public static class Fines
{
    public const int PerDay = 5;
    public const int Most = 100;

    /// <summary>ค่าปรับเป็นบาทเมื่อช้าไปกี่วัน ไม่เกินเพดาน คืนก่อนกำหนดไม่ต้องเสีย</summary>
    public static int For(int daysLate) => Math.Clamp(daysLate * PerDay, 0, Most);
}
