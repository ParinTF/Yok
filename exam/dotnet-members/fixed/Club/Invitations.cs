namespace Club;

/// <summary>คำเชิญที่ส่งไปแล้ว คนหนึ่งได้รับแค่ครั้งเดียว และสมาชิกอยู่แล้วไม่ต้องเชิญ</summary>
public class Invitations(Members members)
{
    private readonly HashSet<string> _sent = new(StringComparer.OrdinalIgnoreCase);

    /// <summary>รายชื่อที่ต้องส่งจริงจากรายการที่วางมา ตามลำดับเดิม</summary>
    public List<string> Send(IEnumerable<string> emails)
    {
        var fresh = new List<string>();
        foreach (var email in emails.Select(typed => typed.Trim()))
        {
            if (members.Find(email) is null && _sent.Add(email))
            {
                fresh.Add(email);
            }
        }

        return fresh;
    }
}
