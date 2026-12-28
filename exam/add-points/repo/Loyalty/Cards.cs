namespace Loyalty;

/// <summary>บัตรสมาชิก เลขบัตรพิมพ์มีขีดหรือไม่มีก็ได้ เช่น 12-3456 กับ 123456 คือใบเดียวกัน</summary>
public class Cards
{
    private readonly Dictionary<string, string> _names = [];

    /// <summary>เลขบัตรแบบที่ใช้เก็บและเทียบกันทุกที่</summary>
    public static string Normalize(string card) => card.Replace("-", "").Trim();

    public void Issue(string card, string name) => _names[Normalize(card)] = name;

    public string? NameOf(string card) => _names.GetValueOrDefault(Normalize(card));
}
