namespace Dining;

/// <summary>โต๊ะในร้าน เลขโต๊ะกับจำนวนที่นั่ง</summary>
public class Tables(IReadOnlyDictionary<int, int> seats)
{
    private readonly HashSet<int> _taken = [];

    /// <summary>ให้โต๊ะเล็กที่สุดที่นั่งพอ คืนเลขโต๊ะ หรือ null ถ้าไม่มีโต๊ะว่างที่นั่งพอ</summary>
    public int? Take(int guests)
    {
        Party.Check(guests);
        var free = seats.Where(table => table.Value >= guests && !_taken.Contains(table.Key)).ToList();
        if (free.Count == 0)
        {
            return null;
        }

        var best = free.OrderBy(table => table.Value).ThenBy(table => table.Key).First().Key;
        _taken.Add(best);
        return best;
    }

    public void Free(int table) => _taken.Remove(table);
}
