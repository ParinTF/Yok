namespace Loyalty.Tests;

public class CardsTests
{
    [Fact]
    public void DashesDoNotMatter()
    {
        var cards = new Cards();
        cards.Issue("12-3456", "มะลิ");
        Assert.Equal("มะลิ", cards.NameOf("123456"));
        Assert.Null(cards.NameOf("999999"));
    }
}
