namespace Loyalty;

/// <summary>แต้มสะสมของสมาชิกทุกคน</summary>
public class PointsBook
{
    private const decimal BahtPerPoint = 25;
    private const decimal PointsPerBaht = 10;
    private const int DaysToUse = 365;

    private readonly Dictionary<string, List<Batch>> _batches = [];

    /// <summary>จ่ายทุก 25 บาทได้ 1 แต้ม คืนแต้มที่ได้ครั้งนี้</summary>
    public int Earn(string member, decimal paid, DateOnly day)
    {
        var points = (int)decimal.Floor(paid / BahtPerPoint);
        var card = Cards.Normalize(member);
        if (!_batches.TryGetValue(card, out var batches))
        {
            _batches[card] = batches = [];
        }

        batches.Add(new Batch(day, points));
        return points;
    }

    /// <summary>แต้มที่ใช้ได้ในวันนั้น</summary>
    public int Balance(string member, DateOnly day) => Usable(member, day).Sum(batch => batch.Left);

    /// <summary>ใช้แต้ม คืนส่วนลดเป็นบาท</summary>
    public decimal Redeem(string member, int points, DateOnly day)
    {
        if (Balance(member, day) < points)
        {
            throw new InvalidOperationException("แต้มไม่พอ");
        }

        var left = points;
        foreach (var batch in Usable(member, day).OrderBy(batch => batch.Earned))
        {
            var used = Math.Min(left, batch.Left);
            batch.Left -= used;
            left -= used;
        }

        return points / PointsPerBaht;
    }

    private List<Batch> Usable(string member, DateOnly day) =>
        _batches.GetValueOrDefault(Cards.Normalize(member), [])
            .Where(batch => day <= batch.Earned.AddDays(DaysToUse))
            .ToList();

    private class Batch(DateOnly earned, int points)
    {
        public DateOnly Earned { get; } = earned;

        public int Left { get; set; } = points;
    }
}
