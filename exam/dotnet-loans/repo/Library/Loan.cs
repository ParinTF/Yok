namespace Library;

/// <summary>การยืมหนึ่งครั้ง Due คือวันครบกำหนด พร้อมเวลาที่ยืมไป</summary>
/// <remarks>ทุกอย่างนับเป็นวันตามปฏิทิน กี่โมงไม่เกี่ยว คืนวันไหนก็ได้ถึงวันครบกำหนดถือว่าตรงเวลา</remarks>
public record Loan(string Title, DateTime Due)
{
    public const decimal FinePerDay = 5m;

    /// <summary>ค่าปรับ คิดเป็นรายวัน สูงสุด 100 บาท</summary>
    public decimal Fine(DateTime returned)
    {
        var late = (returned - Due).Days;
        return late > 0 ? Math.Min(late * FinePerDay, 100m) : 0m;
    }
}
