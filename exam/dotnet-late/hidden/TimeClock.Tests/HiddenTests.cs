namespace TimeClock.Tests;

public class HiddenTests
{
    private static TimeOnly At(string time) => TimeOnly.Parse(time);

    [Theory]
    [InlineData("08:00:00", 0)]
    [InlineData("08:00:01", 0)]
    [InlineData("08:00:59", 0)]
    [InlineData("08:01:00", 1)]
    [InlineData("08:05:59", 5)]
    [InlineData("07:59:59", 0)]
    [InlineData("06:30:00", 0)]
    public void HiddenLate(string scanned, int minutes) => Assert.Equal(minutes, Rules.Late(new(8, 0), At(scanned)));

    [Theory]
    [InlineData("08:00:10", "17:00:50", 540)]
    [InlineData("08:00:50", "17:00:10", 540)]
    [InlineData("08:00:59", "08:01:00", 1)]
    [InlineData("08:00:00", "08:00:59", 0)]
    public void HiddenWorked(string scannedIn, string scannedOut, int minutes) =>
        Assert.Equal(minutes, Rules.Worked(At(scannedIn), At(scannedOut)));

    [Fact]
    public void HiddenCard() =>
        Assert.Equal("ทำงาน 540 นาที", new Card(new(8, 0), At("08:00:30"), At("17:00:05")).Text());
}
