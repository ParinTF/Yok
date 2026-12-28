namespace Clinic;

/// <summary>ข้อความบนจอหน้าห้องตรวจ</summary>
public static class Board
{
    /// <summary>บรรทัดแรกบอกเลขล่าสุด แล้วตามด้วยบรรทัดละหนึ่งคิว</summary>
    public static string Show(IEnumerable<Ticket> tickets)
    {
        if (!tickets.Any())
        {
            return "ไม่มีคิว";
        }
        var lines = tickets.Select(ticket => $"{ticket.Number:000} {ticket.Name}");
        return $"คิวล่าสุด {tickets.Max(ticket => ticket.Number):000}\n{string.Join("\n", lines)}";
    }
}
