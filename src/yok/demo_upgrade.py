"""บทของโมเดลปลอมสำหรับ yok demo upgrade

เว็บตัวอย่างเป็น .NET Core 3.1 ที่ตั้งภาษาเป็นไทย เรื่องที่อยากให้ดูคือ build ผ่านไม่ได้แปลว่าใช้ได้

- ช่องเลือกวันที่เปลี่ยนจากปี พ.ศ. เป็น ค.ศ. เอง โดยไม่มี error สักบรรทัด
- API ที่ไม่มีหน้าไหนลิงก์ไป ส่งข้อมูลเปลี่ยนรูป ตัวจับผิดต้องอ่านโค้ดถึงจะเจอ
- ตัวที่ 3 แก้น้อยที่สุด แต่แพ้เพราะไม่ผ่านเรื่องที่ตัวจับผิดของตัวที่ 1 เจอ
"""

from __future__ import annotations

from .demo import EXAMPLES

REPO = EXAMPLES / "loan-desk"

BUMP = """sed -i 's/netcoreapp3.1/net10.0/; s/"3.1.32"/"10.0.1"/' LoanDesk.csproj"""

# ให้ช่องกรอกใช้ปีตามภาษาของเว็บเหมือนเดิม
THAI_YEARS = r"""
sed -i -f - Startup.cs <<'EOF'
s/^using Microsoft.EntityFrameworkCore;/using Microsoft.AspNetCore.Mvc.Rendering;\n&/
s/AddRazorPages();/AddRazorPages().AddViewOptions(options =>\n                options.HtmlHelperOptions.FormInputRenderMode = FormInputRenderMode.AlwaysUseCurrentCulture);/
EOF""".strip()

OLD_JSON = r"""
sed -i -f - Startup.cs <<'EOF'
s/AddControllers();/AddControllers().AddJsonOptions(options =>\n                options.JsonSerializerOptions.Converters.Add(new TimeSpanConverter()));/
EOF""".strip()

CONVERTER = """
cat > TimeSpanConverter.cs <<'EOF'
using System;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace LoanDesk
{
    /// <summary>เขียน TimeSpan แบบ .NET Core 3.1 เพราะจอหน้าห้องอ่าน length.days อยู่</summary>
    public class TimeSpanConverter : JsonConverter<TimeSpan>
    {
        public override TimeSpan Read(ref Utf8JsonReader reader, Type type, JsonSerializerOptions options) =>
            throw new NotSupportedException();

        public override void Write(Utf8JsonWriter writer, TimeSpan value, JsonSerializerOptions options)
        {
            writer.WriteStartObject();
            writer.WriteNumber("ticks", value.Ticks);
            writer.WriteNumber("days", value.Days);
            writer.WriteNumber("hours", value.Hours);
            writer.WriteNumber("milliseconds", value.Milliseconds);
            writer.WriteNumber("minutes", value.Minutes);
            writer.WriteNumber("seconds", value.Seconds);
            writer.WriteNumber("totalDays", value.TotalDays);
            writer.WriteNumber("totalHours", value.TotalHours);
            writer.WriteNumber("totalMilliseconds", value.TotalMilliseconds);
            writer.WriteNumber("totalMinutes", value.TotalMinutes);
            writer.WriteNumber("totalSeconds", value.TotalSeconds);
            writer.WriteEndObject();
        }
    }
}
EOF""".strip()

SHORT_CONVERTER = """
cat > TimeSpanConverter.cs <<'EOF'
using System;
using System.Text.Json;
using System.Text.Json.Serialization;

namespace LoanDesk
{
    /// <summary>จอหน้าห้องอ่าน length.days จึงต้องส่ง TimeSpan ออกไปเป็น object แบบเดิม</summary>
    public class TimeSpanConverter : JsonConverter<TimeSpan>
    {
        public override TimeSpan Read(ref Utf8JsonReader reader, Type type, JsonSerializerOptions options) =>
            throw new NotSupportedException();

        public override void Write(Utf8JsonWriter writer, TimeSpan value, JsonSerializerOptions options) =>
            JsonSerializer.Serialize(writer, new
            {
                value.Ticks, value.Days, value.Hours, value.Milliseconds, value.Minutes, value.Seconds,
                value.TotalDays, value.TotalHours, value.TotalMilliseconds, value.TotalMinutes, value.TotalSeconds,
            }, options);
    }
}
EOF""".strip()

SCRIPT = {
    "fixer-1": [
        """\
ดูก่อนว่าเว็บนี้ตั้งค่าอะไรไว้บ้าง

```bash
cat LoanDesk.csproj Startup.cs
```""",
        f"""\
มีโปรเจคเดียวกับ package เดียว เปลี่ยนรุ่นทั้งคู่ แล้วให้ pages เทียบกับเว็บเดิม

```bash
{BUMP}
pages
```""",
        f"""\
build ผ่านและเปิดได้ แต่ช่องกำหนดคืนเปลี่ยนจากปี พ.ศ. เป็น ค.ศ. คนที่พิมพ์ปี พ.ศ. อยู่ทุกวันจะกรอกผิด ตั้งให้เป็นแบบเดิม

```bash
{THAI_YEARS}
pages
```""",
        """\
ย้ายเว็บเป็น .NET 10 แล้ว ช่องกำหนดคืนในรุ่นใหม่เปลี่ยนเป็นปี ค.ศ. เอง เลยตั้งให้ใช้ พ.ศ. เหมือนเดิม

TASK_DONE""",
        f"""\
จริง ไม่มีหน้าไหนลิงก์ไปเลยมองไม่เห็น เขียนตัวแปลงให้ TimeSpan ออกมาเป็นแบบเดิม

```bash
{CONVERTER}
{OLD_JSON}
pages
```""",
        """\
ย้ายเว็บเป็น .NET 10 แล้ว มีสองเรื่องที่รุ่นใหม่เปลี่ยนเองและตั้งกลับให้เหมือนเดิม คือช่องกำหนดคืนใช้ปี พ.ศ. และ API ที่จอหน้าห้องเรียกยังส่ง length.days

TASK_DONE""",
    ],
    "critic-1": [
        """\
หน้าเว็บเหมือนเดิมหมดแล้ว หาทางเข้าที่ไม่มีลิงก์ไปถึง

```bash
grep -rn "Route(" --include=*.cs --exclude-dir=obj .
cat LoansController.cs
```""",
        """\
จอหน้าห้องเรียก API นี้ทุกนาทีและอ่าน length.days ซึ่งมาจาก TimeSpan รุ่นใหม่เขียน TimeSpan เป็น JSON คนละแบบ

WHY: จอหน้าห้องอ่าน length.days จาก /api/loans/1 แต่รุ่นใหม่ส่ง length มาเป็นข้อความ จอจะไม่รู้ว่ายืมไปกี่วัน
TRY: GET /api/loans/1
TASK_DONE""",
        """\
เรื่อง length หายแล้ว ลองรหัสที่ไม่มีจริงกับรหัสที่ไม่ใช่ตัวเลข

TRY: GET /api/loans/99
TRY: GET /api/loans/abc
TASK_DONE""",
        """\
ตอบเหมือนกันหมด หาที่ต่างไม่เจอแล้ว

TRY: none
TASK_DONE""",
    ],
    "fixer-2": [
        """\
ก่อนแก้ ดูว่าเว็บนี้ใช้อะไรที่สองรุ่นทำไม่เหมือนกันบ้าง

```bash
grep -rnE "TimeSpan|DataType|Localization|BinaryFormatter|ApiController" --include=*.cs .
cat LoanDesk.csproj
```""",
        f"""\
เจอสองเรื่อง คือช่องวันที่ในเว็บภาษาไทย กับ TimeSpan ที่ส่งออกทาง API จัดการทั้งคู่ไปพร้อมกับเปลี่ยนรุ่น

```bash
{BUMP}
{THAI_YEARS}
{SHORT_CONVERTER}
{OLD_JSON}
pages
```""",
        """\
ย้ายเว็บเป็น .NET 10 แล้ว สองเรื่องที่รุ่นใหม่ทำไม่เหมือนเดิมถูกตั้งกลับ คือปี พ.ศ. ในช่องกำหนดคืน และรูปแบบ length ที่จอหน้าห้องอ่านจาก API

TASK_DONE""",
    ],
    "critic-2": [
        """\
API ที่จอหน้าห้องเรียกไม่มีหน้าไหนลิงก์ไป ลองยิงดูทั้งรหัสที่มีและไม่มี

TRY: GET /api/loans/1
TRY: GET /api/loans/99
TASK_DONE""",
        """\
ตอบเหมือนกันทั้งคู่ หาที่ต่างไม่เจอ

TRY: none
TASK_DONE""",
    ],
    "fixer-3": [
        """\
ไปให้ถึง pages เร็วที่สุด เอาไฟล์โปรเจคหน้าตาแบบที่ .NET 10 สร้างให้มาใช้เลย

```bash
cat > LoanDesk.csproj <<'EOF'
<Project Sdk="Microsoft.NET.Sdk.Web">

  <PropertyGroup>
    <TargetFramework>net10.0</TargetFramework>
    <Nullable>enable</Nullable>
    <ImplicitUsings>enable</ImplicitUsings>
  </PropertyGroup>

  <ItemGroup>
    <PackageReference Include="Microsoft.EntityFrameworkCore.InMemory" Version="10.0.1" />
  </ItemGroup>

</Project>
EOF
pages
```""",
        """\
build ผ่าน แต่เว็บเปิดไม่ขึ้น เพราะ Nullable ที่ติดมากับไฟล์แบบใหม่ทำให้หมายเหตุที่เคยเว้นว่างได้กลายเป็นบังคับ เอาออก

```bash
sed -i '/Nullable/d; /ImplicitUsings/d' LoanDesk.csproj
pages
```""",
        f"""\
เหลือปีในช่องกำหนดคืนที่เปลี่ยนเป็น ค.ศ. ตั้งกลับเป็น พ.ศ.

```bash
{THAI_YEARS}
pages
```""",
        """\
ย้ายเว็บเป็น .NET 10 แล้ว และตั้งช่องกำหนดคืนให้ใช้ปี พ.ศ. เหมือนเดิม

TASK_DONE""",
    ],
    "critic-3": [
        """\
ลองกรอกแบบที่คนใช้จริงอาจกรอก ทั้งวันที่ผิดรูปแบบและหมายเหตุที่มีเครื่องหมาย

TRY: FORM /Borrow/2 Borrower=สมชาย&DueDate=31/12/2569&Note=<b>ด่วน</b>
TRY: GET /Borrow/99
TASK_DONE""",
        """\
ฟอร์มตอบเหมือนกันทุกแบบที่ลอง

TRY: none
TASK_DONE""",
    ],
}
