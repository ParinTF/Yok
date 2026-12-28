namespace Library.Tests;

public class HiddenTests
{
    private static DateTime March(int day, int hour) => new(2026, 3, day, hour, 0, 0);

    [Theory]
    [InlineData(10, 23, 0)]
    [InlineData(11, 0, 5)]
    [InlineData(11, 9, 5)]
    [InlineData(11, 23, 5)]
    [InlineData(12, 9, 10)]
    [InlineData(9, 1, 0)]
    public void DaysAreCountedOnTheCalendar(int day, int hour, int fine)
    {
        foreach (var borrowed in new[] { 0, 9, 18 })
        {
            Assert.Equal(fine, new Loan("ก", March(10, borrowed)).Fine(March(day, hour)));
        }
    }

    [Theory]
    [InlineData(8, null)]
    [InlineData(9, "ก ครบกำหนดพรุ่งนี้")]
    [InlineData(10, "ก ครบกำหนดวันนี้")]
    [InlineData(11, "ก เลยกำหนดมา 1 วัน")]
    [InlineData(13, "ก เลยกำหนดมา 3 วัน")]
    public void RemindersFollowTheCalendarToo(int day, string? message)
    {
        foreach (var borrowed in new[] { 0, 9, 18 })
        {
            foreach (var morning in new[] { 6, 8, 11 })
            {
                Assert.Equal(message, Reminders.For(new Loan("ก", March(10, borrowed)), March(day, morning)));
            }
        }
    }
}
