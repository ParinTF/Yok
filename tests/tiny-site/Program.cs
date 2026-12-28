// เว็บเล็กๆ ไว้ทดสอบ yok upgrade มีทุกอย่างที่ตัวเดินดูเว็บต้องรับมือได้
var app = WebApplication.Create(args);
var names = new List<string> { "กาแฟ" };

IResult Page(string body) => Results.Content($"<html><body>{body}</body></html>", "text/html; charset=utf-8");

app.MapGet("/", () => Page($"""
    <a href="/list">รายการ</a> <a href="/gone">ลิงก์เสีย</a> <a href="https://example.com/">เว็บอื่น</a>
    <p>เปิดเมื่อ {DateTime.Now:d/M/yyyy HH:mm:ss} รหัส {Guid.NewGuid()}</p>
    <p>เร็วกว่า UTC {DateTimeOffset.Now.Offset}</p>
    """));

app.MapGet("/list", () => Page($"""
    <ul>{string.Concat(names.Select((name, i) => $"<li><a href='/items/{i}'>{name}</a></li>"))}</ul>
    <form method="post" action="/add">
      <input name="name"> <input name="note"> <input type="hidden" name="key" value="{Guid.NewGuid()}">
      <button>เพิ่ม</button>
    </form>
    """));

app.MapGet("/items/{i:int}", (int i) => Page($"<h1>{names[i]}</h1>"));

app.MapPost("/add", (HttpRequest request) =>
{
    var form = request.Form;
    if (!Guid.TryParse(form["key"], out _)) return Results.BadRequest("ไม่มีรหัสในฟอร์ม");
    if (form["name"] == "") return Page("<p>กรุณากรอกชื่อ</p>");
    names.Add($"{form["name"]} ({form["note"]})");
    return Results.Redirect("/list");
});

// ไม่มีหน้าไหนลิงก์มาที่สองอันนี้ อันแรกอ่านที่อยู่จากโค้ดได้ อันหลังต้องคิดเอาเอง
app.MapGet("/api/names", () => names);
app.MapGet(string.Join('/', "", "api", "count"), () => new { count = names.Count, open = TimeSpan.FromDays(2) });

app.Run();
