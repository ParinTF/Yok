namespace Till.Tests;

public class ReceiptTests
{
    [Fact]
    public void PrintsEveryLineAndTheTotal()
    {
        var receipt = new Receipt([new("ไข่", 5, 10), new("ส้ม", 60, 1.5m)]);
        Assert.Equal(["ไข่ 50.00", "ส้ม 90.00", "รวม 140.00"], receipt.Print());
        Assert.Equal(60, receipt.Change(200));
    }
}
