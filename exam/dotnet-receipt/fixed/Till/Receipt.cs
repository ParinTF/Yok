namespace Till;

public record Line(string Name, decimal Price, decimal Quantity);

public class Receipt(IReadOnlyList<Line> lines)
{
    public decimal Total => lines.Sum(Amount);

    public decimal Change(decimal paid) => paid - Total;

    public IEnumerable<string> Print() =>
        [.. lines.Select(line => $"{line.Name} {Amount(line):0.00}"), $"รวม {Total:0.00}"];

    private static decimal Amount(Line line) =>
        Math.Round(line.Price * line.Quantity, 2, MidpointRounding.AwayFromZero);
}
