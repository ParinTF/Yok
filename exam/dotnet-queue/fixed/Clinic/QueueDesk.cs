namespace Clinic;

/// <summary>บัตรคิวหนึ่งใบ</summary>
public record Ticket(int Number, string Name);

/// <summary>โต๊ะออกบัตรคิวของหนึ่งวัน เลขเริ่มจาก 1 ไม่ซ้ำและไม่ข้าม</summary>
public class QueueDesk
{
    private int _last;

    /// <summary>คนมาคนเดียว</summary>
    public Ticket Issue(string name) => new(++_last, name);

    /// <summary>คนมาเป็นกลุ่ม ได้เลขติดกันตามลำดับชื่อ บัตรที่ออกแล้วเลขไม่เปลี่ยนอีก</summary>
    public IEnumerable<Ticket> IssueAll(IEnumerable<string> names) => names.Select(Issue).ToList();
}
