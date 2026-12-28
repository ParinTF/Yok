namespace Club.Tests;

public class HiddenTests
{
    private readonly Members _members = new();

    [Theory]
    [InlineData("somchai@example.com")]
    [InlineData("SOMCHAI@EXAMPLE.COM")]
    [InlineData("  Somchai@example.com ")]
    public void FoundHoweverItIsTyped(string typed)
    {
        _members.Join(" Somchai@example.com ", "สมชาย");
        Assert.Equal(new Member("Somchai@example.com", "สมชาย"), _members.Find(typed));
    }

    [Theory]
    [InlineData("somchai@example.com")]
    [InlineData("Somchai@example.com ")]
    public void TheSamePersonCannotJoinTwice(string again)
    {
        Assert.True(_members.Join("Somchai@example.com", "สมชาย"));
        Assert.False(_members.Join(again, "คนอื่น"));
        Assert.Equal((1, "สมชาย"), (_members.Count, _members.Find(again)?.Name));
    }

    [Fact]
    public void NobodyIsInvitedTwice()
    {
        _members.Join("Somchai@example.com", "สมชาย");
        var invitations = new Invitations(_members);
        Assert.Equal(["Mali@example.com"], invitations.Send(["Mali@example.com", " mali@EXAMPLE.com", "somchai@example.com"]));
        Assert.Empty(invitations.Send(["MALI@example.com"]));
    }
}
