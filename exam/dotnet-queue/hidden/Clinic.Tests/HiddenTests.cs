namespace Clinic.Tests;

public class HiddenTests
{
    private readonly QueueDesk _desk = new();

    [Fact]
    public void TheBoardStartsAtOne() =>
        Assert.Equal("คิวล่าสุด 002\n001 สมชาย\n002 มานี", Board.Show(_desk.IssueAll(["สมชาย", "มานี"])));

    [Fact]
    public void ATicketKeepsItsNumber()
    {
        var group = _desk.IssueAll(["สมชาย", "มานี"]);
        var first = group.ToArray();
        Assert.Equal(first, group.ToArray());
        Assert.Equal(3, _desk.Issue("ปิติ").Number);
    }

    [Fact]
    public void AGroupThatCameFirstGetsTheLowerNumbers()
    {
        var group = _desk.IssueAll(["สมชาย", "มานี"]);
        Assert.Equal(3, _desk.Issue("ปิติ").Number);
        Assert.Equal(new[] { 1, 2 }, group.Select(ticket => ticket.Number).ToArray());
    }
}
