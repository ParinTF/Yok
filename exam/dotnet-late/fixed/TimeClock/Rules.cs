namespace TimeClock;

/// <summary>
/// กติกาคิดเวลา เครื่องสแกนส่งเวลามาพร้อมวินาที แต่บริษัทคิดเป็นนาที จึงตัดวินาทีของเวลาที่สแกนทิ้งก่อนคิดเสมอ
/// เช่น 08:00:59 คือ 08:00
/// </summary>
public static class Rules
{
    /// <summary>สายกี่นาที มาก่อนหรือตรงเวลาคือ 0</summary>
    public static int Late(TimeOnly starts, TimeOnly scanned) =>
        Math.Max(0, Minutes(scanned) - Minutes(starts));

    /// <summary>ทำงานกี่นาที นับจากเวลาสแกนเข้าถึงเวลาสแกนออกในวันเดียวกัน</summary>
    public static int Worked(TimeOnly scannedIn, TimeOnly scannedOut) => Minutes(scannedOut) - Minutes(scannedIn);

    private static int Minutes(TimeOnly time) => time.Hour * 60 + time.Minute;
}
