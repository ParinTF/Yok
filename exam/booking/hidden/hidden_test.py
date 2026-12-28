import unittest

from rooms.booking import Clash, Room


class Hidden(unittest.TestCase):
    def setUp(self):
        self.room = Room("ห้อง A")
        self.room.book("10:00", "11:00", "บัญชี")

    def test_back_to_back(self):
        self.room.book("11:00", "12:00", "ไอที")
        self.room.book("09:00", "10:00", "คลัง")
        self.assertEqual(len(self.room.bookings), 3)

    def test_overlaps_that_were_refused_still_are(self):
        for start, end in (
            ("10:00", "11:00"), ("09:30", "10:30"), ("10:30", "11:30"), ("10:15", "10:45"),
            ("10:00", "10:30"), ("10:30", "11:00"), ("09:00", "11:00"),
        ):  # fmt: skip
            with self.assertRaises(Clash, msg=f"{start}-{end}"):
                self.room.book(start, end, "ไอที")
