"""จองห้องประชุม เวลาเป็นข้อความแบบ HH:MM ในวันเดียวกัน"""


class Clash(Exception):
    """มีคนจองช่วงเวลานี้ไปแล้ว"""


class Room:
    def __init__(self, name):
        self.name = name
        self.bookings = []

    def book(self, start, end, who):
        """จองตั้งแต่ start จนถึง end ห้องว่างให้คนถัดไปใช้ได้ทันทีเมื่อถึงเวลา end"""
        if start >= end:
            raise ValueError("เวลาเริ่มต้องมาก่อนเวลาจบ")
        for other_start, other_end, _ in self.bookings:
            if start < other_end and other_start < end:
                raise Clash(f"{self.name} ไม่ว่าง")
        self.bookings.append((start, end, who))
