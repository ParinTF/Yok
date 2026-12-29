namespace Store.Tests;

public class ShippingTests
{
    [Theory]
    [InlineData(100, 40)]
    [InlineData(499, 40)]
    [InlineData(500, 0)]
    public void FreeFromFiveHundred(decimal goods, decimal fee) => Assert.Equal(fee, Shipping.For(goods));

    [Fact]
    public void AsksForTheRest()
    {
        Assert.Equal("ซื้ออีก 50 บาท ส่งฟรี", Basket.Nudge(450));
        Assert.Equal("", Basket.Nudge(500));
    }

    [Fact]
    public void AddsTheFee() => Assert.Equal("รวม 140.00 บาท", Basket.Total(100));
}
