namespace TimeClock;

/// <summary>บัตรลงเวลาของวันหนึ่ง</summary>
public record Card(TimeOnly Starts, TimeOnly In, TimeOnly Out)
{
    public string Text()
    {
        var late = Rules.Late(Starts, In);
        var worked = $"ทำงาน {Rules.Worked(In, Out)} นาที";
        return late == 0 ? worked : $"{worked} สาย {late} นาที";
    }
}
