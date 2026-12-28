namespace Loyalty.Tests;

public class HiddenTests
{
    private static readonly DateOnly Start = new(2026, 1, 1);
    private readonly PointsBook _book = new();

    [Theory]
    [InlineData(24.99, 0)]
    [InlineData(25, 1)]
    [InlineData(1249.75, 49)]
    public void PointsForMoney(double paid, int points)
    {
        Assert.Equal(points, _book.Earn("1", (decimal)paid, Start));
        Assert.Equal(points, _book.Balance("1", Start));
    }

    [Fact]
    public void PointsLastAYear()
    {
        _book.Earn("1", 250, Start);
        Assert.Equal(10, _book.Balance("1", Start.AddDays(365)));
        Assert.Equal(0, _book.Balance("1", Start.AddDays(366)));
    }

    [Fact]
    public void TheOldestPointsGoFirst()
    {
        _book.Earn("1", 2500, Start);
        _book.Earn("1", 2500, Start.AddDays(100));
        Assert.Equal(12m, _book.Redeem("1", 120, Start.AddDays(200)));
        Assert.Equal(80, _book.Balance("1", Start.AddDays(200)));
        Assert.Equal(80, _book.Balance("1", Start.AddDays(400)));
        Assert.Equal(0, _book.Balance("1", Start.AddDays(466)));
    }

    [Fact]
    public void TheOldestPointsGoFirstEvenWhenEnteredLate()
    {
        _book.Earn("1", 250, Start.AddDays(100));
        _book.Earn("1", 250, Start);
        _book.Redeem("1", 10, Start.AddDays(100));
        Assert.Equal(10, _book.Balance("1", Start.AddDays(400)));
    }

    [Fact]
    public void NotEnoughChangesNothing()
    {
        _book.Earn("1", 250, Start);
        Assert.Throws<InvalidOperationException>(() => _book.Redeem("1", 11, Start));
        Assert.Throws<InvalidOperationException>(() => _book.Redeem("1", 10, Start.AddDays(366)));
        Assert.Throws<InvalidOperationException>(() => _book.Redeem("2", 1, Start));
        Assert.Equal(10, _book.Balance("1", Start));
    }

    [Fact]
    public void PartOfABaht()
    {
        _book.Earn("1", 2500, Start);
        Assert.Equal(1.5m, _book.Redeem("1", 15, Start));
    }

    [Fact]
    public void CardsAreTheSameWithOrWithoutDashes()
    {
        _book.Earn("12-3456", 250, Start);
        Assert.Equal(10, _book.Balance("123456", Start));
        _book.Redeem("123456", 4, Start);
        Assert.Equal(6, _book.Balance("12-3456", Start));
    }
}
