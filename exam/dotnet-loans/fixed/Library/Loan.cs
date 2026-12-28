namespace Library;

/// <summary>การยืมหนึ่งครั้ง Due คือวันครบกำหนด พร้อมเวลาที่ยืมไป</summary>
/// <remarks>ทุกอย่างนับเป็นวันตามปฏิทิน กี่โมงไม่เกี่ยว คืนวันไหนก็ได้ถึงวันครบกำหนดถือว่าตรงเวลา</remarks>
public record Loan(string Title, DateTime Due)
{
    public const decimal FinePerDay = 5m;

    /// <summary>เลยกำหนดมากี่วัน ติดลบคือยังไม่ถึง</summary>
    public int DaysLate(DateTime now) => (now.Date - Due.Date).Days;

    /// <summary>ค่าปรับ คิดเป็นรายวัน สูงสุด 100 บาท</summary>
    public decimal Fine(DateTime returned) =>
        Math.Clamp(DaysLate(returned) * FinePerDay, 0m, 100m);
}
