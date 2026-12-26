namespace Shop.Tests;

public class PricingTests
{
    [Fact]
    public void SmallOrderPaysFullPrice() => Assert.Equal(300m, Pricing.Subtotal(100m, 3));

    [Fact]
    public void LargeOrderGetsTheDiscount() => Assert.Equal(1800m, Pricing.Subtotal(100m, 20));

    [Fact]
    public void VatIsAdded() => Assert.Equal(107m, Pricing.TotalWithVat(100m, 1));
}
