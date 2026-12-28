"""ส่งออกตารางเป็น CSV ตาม RFC 4180 ให้ Excel เปิดได้"""


def cell(value):
    text = "" if value is None else str(value)
    if any(mark in text for mark in ',"\r\n'):
        return '"' + text.replace('"', '""') + '"'
    return text


def to_csv(rows):
    """แต่ละแถวเป็นรายการของค่า ขึ้นบรรทัดใหม่ด้วย CRLF"""
    return "".join(",".join(cell(value) for value in row) + "\r\n" for row in rows)
