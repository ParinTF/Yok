namespace Store.Tests;

public class HiddenTests
{
    [Theory]
    [InlineData("0", "30")]
    [InlineData("299.99", "30")]
    [InlineData("300", "0")]
    [InlineData("450", "0")]
    [InlineData("500", "0")]
    public void HiddenFee(string goods, string fee) =>
        Assert.Equal(decimal.Parse(fee), Shipping.For(decimal.Parse(goods)));

    [Theory]
    [InlineData("250", "ซื้ออีก 50 บาท ส่งฟรี")]
    [InlineData("299.5", "ซื้ออีก 0.5 บาท ส่งฟรี")]
    [InlineData("300", "")]
    [InlineData("420", "")]
    public void HiddenNudge(string goods, string text) => Assert.Equal(text, Basket.Nudge(decimal.Parse(goods)));

    [Fact]
    public void HiddenTotal()
    {
        Assert.Equal("รวม 130.00 บาท", Basket.Total(100));
        Assert.Equal("รวม 300.00 บาท", Basket.Total(300));
    }
}
