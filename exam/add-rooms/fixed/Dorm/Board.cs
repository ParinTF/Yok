namespace Dorm;

/// <summary>ใครเช่าห้องไหน ตั้งแต่วันไหนถึงวันไหน</summary>
public class Board(IEnumerable<string> rooms)
{
    private readonly List<string> _rooms = [.. rooms];
    private readonly HashSet<string> _closed = [];
    private readonly List<Stay> _stays = [];

    /// <summary>ปิดห้องไว้ซ่อม จนกว่าจะเปิดใหม่ไม่ให้ใครเข้าอยู่</summary>
    public void Close(string room) => _closed.Add(room);

    public void Open(string room) => _closed.Remove(room);

    /// <summary>วันที่คนเก่าย้ายออก คนใหม่ย้ายเข้าได้เลย</summary>
    public void Book(string room, DateOnly from, DateOnly to)
    {
        if (!_rooms.Contains(room))
        {
            throw new KeyNotFoundException($"ไม่มีห้อง {room}");
        }

        if (!IsFree(room, from, to))
        {
            throw new InvalidOperationException($"ห้อง {room} ไม่ว่าง");
        }

        _stays.Add(new Stay(room, from, to));
    }

    /// <summary>ห้องที่เข้าอยู่ได้ตลอดช่วงนี้ เรียงตามเลขห้อง</summary>
    public IReadOnlyList<string> Free(DateOnly from, DateOnly to)
    {
        if (to <= from)
        {
            throw new ArgumentException("วันออกต้องอยู่หลังวันเข้า", nameof(to));
        }

        return [.. _rooms.Where(room => IsFree(room, from, to)).OrderBy(room => room.Length).ThenBy(room => room, StringComparer.Ordinal)];
    }

    public void Cancel(string room, DateOnly from) =>
        _stays.RemoveAll(stay => stay.Room == room && stay.From == from);

    private bool IsFree(string room, DateOnly from, DateOnly to) =>
        !_closed.Contains(room) && !_stays.Any(stay => stay.Room == room && stay.Overlaps(from, to));

    private record Stay(string Room, DateOnly From, DateOnly To)
    {
        public bool Overlaps(DateOnly from, DateOnly to) => From < to && from < To;
    }
}
