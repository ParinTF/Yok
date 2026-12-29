namespace TimeClock;

/// <summary>
/// กติกาคิดเวลา เครื่องสแกนส่งเวลามาพร้อมวินาที แต่บริษัทคิดเป็นนาที จึงตัดวินาทีของเวลาที่สแกนทิ้งก่อนคิดเสมอ
/// เช่น 08:00:59 คือ 08:00
/// </summary>
public static class Rules
{
    /// <summary>สายกี่นาที มาก่อนหรือตรงเวลาคือ 0</summary>
    public static int Late(TimeOnly starts, TimeOnly scanned) =>
        scanned <= starts ? 0 : (int)Math.Ceiling((scanned - starts).TotalMinutes);

    /// <summary>ทำงานกี่นาที นับจากเวลาสแกนเข้าถึงเวลาสแกนออกในวันเดียวกัน</summary>
    public static int Worked(TimeOnly scannedIn, TimeOnly scannedOut) =>
        (int)Math.Round((scannedOut - scannedIn).TotalMinutes);
}
