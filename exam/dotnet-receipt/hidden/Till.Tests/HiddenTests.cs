namespace Till.Tests;

public class HiddenTests
{
    private static Receipt Bags(int count, decimal weight) =>
        new([.. Enumerable.Repeat(new Line("ผัก", 45, weight), count)]);

    [Fact]
    public void TheTotalIsWhatTheCustomerAddsUp()
    {
        Assert.Equal(45.24m, Bags(3, 0.335m).Total);
        Assert.Equal("รวม 45.24", Bags(3, 0.335m).Print().Last());
    }

    [Fact]
    public void HalfASatangGoesUp()
    {
        Assert.Equal(31.06m, Bags(2, 0.345m).Total);
        Assert.Equal(["ผัก 15.53", "ผัก 15.53", "รวม 31.06"], Bags(2, 0.345m).Print());
    }

    [Fact]
    public void LessThanHalfGoesDown()
    {
        var receipt = new Receipt([new("ถั่ว", 33, 0.101m), new("ถั่ว", 33, 0.101m), new("ถั่ว", 33, 0.101m)]);
        Assert.Equal(9.99m, receipt.Total);
    }

    [Fact]
    public void ChangeComesFromThePrintedTotal() => Assert.Equal(4.76m, Bags(3, 0.335m).Change(50));
}
