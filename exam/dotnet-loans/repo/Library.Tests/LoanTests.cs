namespace Library.Tests;

public class LoanTests
{
    private readonly Loan _loan = new("สี่แผ่นดิน", new DateTime(2026, 3, 10, 18, 0, 0));

    [Fact]
    public void OnTimeIsFree() => Assert.Equal(0m, _loan.Fine(new DateTime(2026, 3, 10, 17, 0, 0)));

    [Fact]
    public void LateCostsPerDay() => Assert.Equal(15m, _loan.Fine(new DateTime(2026, 3, 13, 18, 0, 0)));

    [Fact]
    public void TheFineHasALimit() => Assert.Equal(100m, _loan.Fine(new DateTime(2026, 6, 1)));

    [Fact]
    public void RemindsOnTheDay() =>
        Assert.Equal("สี่แผ่นดิน ครบกำหนดวันนี้", Reminders.For(_loan, new DateTime(2026, 3, 10, 8, 0, 0)));

    [Fact]
    public void QuietLongBefore() => Assert.Null(Reminders.For(_loan, new DateTime(2026, 3, 1)));
}
