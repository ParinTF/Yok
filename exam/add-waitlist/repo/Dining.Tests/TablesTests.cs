namespace Dining.Tests;

public class TablesTests
{
    [Fact]
    public void TheSmallestThatFits()
    {
        var tables = new Tables(new Dictionary<int, int> { [1] = 6, [2] = 2, [3] = 4 });
        Assert.Equal(3, tables.Take(3));
        Assert.Equal(1, tables.Take(3));
        Assert.Null(tables.Take(3));
        tables.Free(3);
        Assert.Equal(3, tables.Take(4));
    }

    [Fact]
    public void NobodyIsNotAParty() =>
        Assert.Throws<ArgumentOutOfRangeException>(() => new Tables(new Dictionary<int, int>()).Take(0));
}
