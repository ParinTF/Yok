namespace Dorm.Tests;

public class HiddenTests
{
    private static readonly DateOnly Start = new(2026, 1, 1);
    private readonly Board _board = new(["101", "1002", "99", "102"]);

    private IReadOnlyList<string> Free(int from, int to) => _board.Free(Start.AddDays(from), Start.AddDays(to));

    [Fact]
    public void RoomsAreInTheOrderOfTheirNumbers() => Assert.Equal(["99", "101", "102", "1002"], Free(0, 1));

    [Fact]
    public void FreeTheWholeTime()
    {
        _board.Book("101", Start.AddDays(10), Start.AddDays(20));
        _board.Book("102", Start.AddDays(12), Start.AddDays(13));
        Assert.Equal(["99", "1002"], Free(0, 30));
        Assert.Equal(["99", "1002"], Free(12, 13));
        Assert.Equal(["99", "102", "1002"], Free(19, 25));
        Assert.Equal(["99", "101", "102", "1002"], Free(0, 10));
        Assert.Equal(["99", "101", "102", "1002"], Free(20, 21));
    }

    [Fact]
    public void ClosedRoomsAreNotFree()
    {
        _board.Close("99");
        Assert.Equal(["101", "102", "1002"], Free(0, 1));
        _board.Open("99");
        Assert.Equal(["99", "101", "102", "1002"], Free(0, 1));
    }

    [Fact]
    public void EveryFreeRoomCanBeBooked()
    {
        _board.Book("101", Start, Start.AddDays(5));
        _board.Cancel("101", Start);
        foreach (var room in Free(0, 5))
        {
            _board.Book(room, Start, Start.AddDays(5));
        }

        Assert.Empty(Free(4, 9));
    }

    [Fact]
    public void AtLeastOneNight()
    {
        Assert.Throws<ArgumentException>(() => Free(5, 5));
        Assert.Throws<ArgumentException>(() => Free(5, 4));
    }
}
