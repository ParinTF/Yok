namespace Clinic.Tests;

public class QueueDeskTests
{
    private readonly QueueDesk _desk = new();

    [Fact]
    public void NumbersFollowEachOther()
    {
        Assert.Equal(new Ticket(1, "สมชาย"), _desk.Issue("สมชาย"));
        Assert.Equal(new Ticket(2, "มานี"), _desk.Issue("มานี"));
    }

    [Fact]
    public void AGroupGetsNumbersInOrder()
    {
        var tickets = _desk.IssueAll(["สมชาย", "มานี"]).ToArray();
        Assert.Equal(new[] { new Ticket(1, "สมชาย"), new Ticket(2, "มานี") }, tickets);
    }

    [Fact]
    public void TheBoardShowsThreeDigits() =>
        Assert.Equal("คิวล่าสุด 007\n007 ปิติ", Board.Show([new Ticket(7, "ปิติ")]));

    [Fact]
    public void TheBoardSaysWhenNobodyIsWaiting() => Assert.Equal("ไม่มีคิว", Board.Show([]));
}
