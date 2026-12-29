namespace TimeClock.Tests;

public class CardTests
{
    private static readonly TimeOnly Eight = new(8, 0);

    [Fact]
    public void OnTime() =>
        Assert.Equal("ทำงาน 540 นาที", new Card(Eight, new(8, 0), new(17, 0)).Text());

    [Fact]
    public void LateAfterAQuarter() =>
        Assert.Equal("ทำงาน 525 นาที สาย 15 นาที", new Card(Eight, new(8, 15), new(17, 0)).Text());

    [Fact]
    public void EarlyIsNotLate() => Assert.Equal(0, Rules.Late(Eight, new(7, 40)));
}
