namespace Dorm.Tests;

public class BoardTests
{
    private static readonly DateOnly Start = new(2026, 1, 1);

    [Fact]
    public void OneRoomOnePersonAtATime()
    {
        var board = new Board(["101", "102"]);
        board.Book("101", Start, Start.AddDays(30));
        board.Book("101", Start.AddDays(30), Start.AddDays(60));
        Assert.Throws<InvalidOperationException>(() => board.Book("101", Start.AddDays(59), Start.AddDays(90)));
    }
}
