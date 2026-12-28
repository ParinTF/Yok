namespace Shop.Tests;

public class HiddenTests
{
    [Theory]
    [InlineData(1, 100)]
    [InlineData(9, 900)]
    [InlineData(10, 900)]
    [InlineData(11, 990)]
    public void AroundTheLimit(int qty, int price) => Assert.Equal(price, Pricing.Subtotal(100m, qty));
}
