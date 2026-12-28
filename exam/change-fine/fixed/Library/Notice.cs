namespace Library;

/// <summary>ข้อความเตือนคนที่คืนช้า</summary>
public static class Notice
{
    /// <summary>บอกค่าปรับของวันนี้ และยอดของพรุ่งนี้ตามที่จะคิดจริง ถ้าเต็มเพดานแล้วบอกแค่วันนี้</summary>
    public static string Text(int daysLate)
    {
        var today = Fines.For(daysLate);
        var text = $"ค้าง {daysLate} วัน ค่าปรับ {today} บาท";
        return today == Fines.Most ? text : $"{text} ถ้าคืนพรุ่งนี้ {Fines.For(daysLate + 1)} บาท";
    }
}
