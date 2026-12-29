namespace Store.Tests;

public class ShippingTests
{
    [Theory]
    [InlineData(100, 30)]
    [InlineData(299, 30)]
    [InlineData(300, 0)]
    public void FreeFromThreeHundred(decimal goods, decimal fee) => Assert.Equal(fee, Shipping.For(goods));

    [Fact]
    public void AsksForTheRest()
    {
        Assert.Equal("ซื้ออีก 50 บาท ส่งฟรี", Basket.Nudge(250));
        Assert.Equal("", Basket.Nudge(300));
    }

    [Fact]
    public void AddsTheFee() => Assert.Equal("รวม 130.00 บาท", Basket.Total(100));
}
