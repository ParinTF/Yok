namespace Library.Tests;

public class HiddenTests
{
    [Theory]
    [InlineData(-3, 0)]
    [InlineData(0, 0)]
    [InlineData(1, 5)]
    [InlineData(3, 15)]
    [InlineData(4, 25)]
    [InlineData(5, 35)]
    [InlineData(11, 95)]
    [InlineData(12, 100)]
    [InlineData(400, 100)]
    public void HiddenFines(int daysLate, int baht) => Assert.Equal(baht, Fines.For(daysLate));

    [Theory]
    [InlineData(2, "ค้าง 2 วัน ค่าปรับ 10 บาท ถ้าคืนพรุ่งนี้ 15 บาท")]
    [InlineData(3, "ค้าง 3 วัน ค่าปรับ 15 บาท ถ้าคืนพรุ่งนี้ 25 บาท")]
    [InlineData(5, "ค้าง 5 วัน ค่าปรับ 35 บาท ถ้าคืนพรุ่งนี้ 45 บาท")]
    [InlineData(11, "ค้าง 11 วัน ค่าปรับ 95 บาท ถ้าคืนพรุ่งนี้ 100 บาท")]
    [InlineData(12, "ค้าง 12 วัน ค่าปรับ 100 บาท")]
    public void HiddenNotices(int daysLate, string text) => Assert.Equal(text, Notice.Text(daysLate));
}
