namespace Dining;

/// <summary>คิวรอโต๊ะ</summary>
public class Waitlist
{
    private readonly List<Waiting> _waiting = [];
    private int _last;

    /// <summary>ต่อท้ายคิว คืนเลขคิวซึ่งไม่ซ้ำกันเลย</summary>
    public int Join(string name, int guests)
    {
        Party.Check(guests);
        _waiting.Add(new Waiting(++_last, name, guests));
        return _last;
    }

    /// <summary>ออกจากคิว</summary>
    public void Leave(int number) => _waiting.RemoveAt(Place(number));

    /// <summary>มีกี่กลุ่มรออยู่ก่อนเลขนี้</summary>
    public int Ahead(int number) => Place(number);

    /// <summary>คืนชื่อของกลุ่มแรกที่นั่งพอแล้วเอาออกจากคิว หรือ null ถ้าไม่มีใครนั่งพอ</summary>
    public string? Next(int seats)
    {
        var next = _waiting.Find(one => one.Guests <= seats);
        if (next is null)
        {
            return null;
        }

        _waiting.Remove(next);
        return next.Name;
    }

    private int Place(int number)
    {
        var place = _waiting.FindIndex(one => one.Number == number);
        return place >= 0 ? place : throw new KeyNotFoundException($"ไม่มีคิว {number}");
    }

    private record Waiting(int Number, string Name, int Guests);
}
