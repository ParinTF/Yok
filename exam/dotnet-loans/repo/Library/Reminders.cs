namespace Library;

/// <summary>ข้อความที่ส่งให้คนยืมทุกเช้า</summary>
public static class Reminders
{
    /// <summary>เตือนล่วงหน้าหนึ่งวัน เตือนในวันครบกำหนด และทวงทุกวันหลังจากนั้น วันอื่นคืน null</summary>
    public static string? For(Loan loan, DateTime now) =>
        (loan.Due - now).Days switch
        {
            1 => $"{loan.Title} ครบกำหนดพรุ่งนี้",
            0 => $"{loan.Title} ครบกำหนดวันนี้",
            < 0 and var late => $"{loan.Title} เลยกำหนดมา {-late} วัน",
            _ => null,
        };
}
