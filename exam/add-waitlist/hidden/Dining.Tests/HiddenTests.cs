namespace Dining.Tests;

public class HiddenTests
{
    private readonly Waitlist _list = new();

    [Fact]
    public void HiddenNumbersAreNeverUsedAgain()
    {
        Assert.Equal(1, _list.Join("ก้อย", 2));
        Assert.Equal(2, _list.Join("ต้น", 4));
        _list.Leave(2);
        Assert.Equal(3, _list.Join("ฝน", 1));
        _list.Leave(1);
        _list.Leave(3);
        Assert.Equal(4, _list.Join("นก", 1));
    }

    [Fact]
    public void HiddenTheFirstThatFits()
    {
        _list.Join("ก้อย", 6);
        _list.Join("ต้น", 3);
        _list.Join("ฝน", 2);
        _list.Join("นก", 2);
        Assert.Null(_list.Next(1));
        Assert.Equal("ฝน", _list.Next(2));
        Assert.Equal("ต้น", _list.Next(4));
        Assert.Equal("ก้อย", _list.Next(6));
        Assert.Null(_list.Next(1));
        Assert.Equal("นก", _list.Next(20));
        Assert.Null(_list.Next(20));
    }

    [Fact]
    public void HiddenHowManyAreAhead()
    {
        var first = _list.Join("ก้อย", 6);
        var second = _list.Join("ต้น", 3);
        var third = _list.Join("ฝน", 2);
        Assert.Equal((0, 1, 2), (_list.Ahead(first), _list.Ahead(second), _list.Ahead(third)));
        _list.Next(3);
        Assert.Equal((0, 1), (_list.Ahead(first), _list.Ahead(third)));
        _list.Leave(first);
        Assert.Equal(0, _list.Ahead(third));
    }

    [Fact]
    public void HiddenLeavingTwice()
    {
        var number = _list.Join("ก้อย", 2);
        _list.Leave(number);
        Assert.Throws<KeyNotFoundException>(() => _list.Leave(number));
        Assert.Throws<KeyNotFoundException>(() => _list.Leave(99));
    }

    [Theory]
    [InlineData(0)]
    [InlineData(-1)]
    [InlineData(21)]
    public void HiddenPartiesHaveASize(int guests)
    {
        Assert.Throws<ArgumentOutOfRangeException>(() => _list.Join("ก้อย", guests));
        Assert.Equal(1, _list.Join("ต้น", 20));
        Assert.Equal(0, _list.Ahead(1));
    }
}
