namespace Club;

public record Member(string Email, string Name);

/// <summary>สมาชิกทั้งหมด หนึ่งอีเมลเป็นได้คนเดียว</summary>
/// <remarks>
/// อีเมลที่ต่างกันแค่ตัวพิมพ์เล็กใหญ่หรือช่องว่างหัวท้ายคืออีเมลเดียวกัน
/// ส่วนที่เก็บไว้และแสดงให้เจ้าตัวเห็นคือแบบที่เขาพิมพ์ตอนสมัคร โดยไม่มีช่องว่าง
/// </remarks>
public class Members
{
    private readonly Dictionary<string, Member> _byEmail = new(StringComparer.OrdinalIgnoreCase);

    public int Count => _byEmail.Count;

    /// <summary>สมัครสมาชิกใหม่ คืน false ถ้าอีเมลนี้มีคนใช้แล้ว</summary>
    public bool Join(string email, string name) =>
        _byEmail.TryAdd(email.Trim(), new Member(email.Trim(), name));

    public Member? Find(string email) => _byEmail.GetValueOrDefault(email.Trim());
}
