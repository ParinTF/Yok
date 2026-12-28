namespace Library.Tests;

public class FineTests
{
    [Theory]
    [InlineData(-1, 0)]
    [InlineData(0, 0)]
    [InlineData(2, 10)]
    [InlineData(10, 85)]
    [InlineData(30, 100)]
    public void CountsTheDays(int daysLate, int baht) => Assert.Equal(baht, Fines.For(daysLate));

    [Fact]
    public void WarnsAboutTomorrow() =>
        Assert.Equal("ค้าง 10 วัน ค่าปรับ 85 บาท ถ้าคืนพรุ่งนี้ 95 บาท", Notice.Text(10));

    [Fact]
    public void DoesNotWarnAtTheLimit() => Assert.Equal("ค้าง 20 วัน ค่าปรับ 100 บาท", Notice.Text(20));
}
