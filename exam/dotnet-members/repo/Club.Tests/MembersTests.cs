namespace Club.Tests;

public class MembersTests
{
    private readonly Members _members = new();

    [Fact]
    public void AMemberCanBeFound()
    {
        Assert.True(_members.Join("a@example.com", "เอ"));
        Assert.Equal("เอ", _members.Find("a@example.com")?.Name);
        Assert.Null(_members.Find("b@example.com"));
    }

    [Fact]
    public void AnEmailIsUsedOnce()
    {
        _members.Join("a@example.com", "เอ");
        Assert.False(_members.Join("a@example.com", "บี"));
    }

    [Fact]
    public void MembersAreNotInvited()
    {
        _members.Join("a@example.com", "เอ");
        var invitations = new Invitations(_members);
        Assert.Equal(["b@example.com"], invitations.Send(["a@example.com", " b@example.com", " b@example.com"]));
        Assert.Empty(invitations.Send([" b@example.com"]));
    }
}
