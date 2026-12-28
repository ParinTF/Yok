import unittest

from rooms.booking import Clash, Room


class BookingTest(unittest.TestCase):
    def setUp(self):
        self.room = Room("ห้อง A")
        self.room.book("10:00", "11:00", "บัญชี")

    def test_free_time(self):
        self.room.book("13:00", "14:00", "ไอที")
        self.assertEqual(len(self.room.bookings), 2)

    def test_overlap(self):
        with self.assertRaises(Clash):
            self.room.book("10:30", "11:30", "ไอที")

    def test_backwards(self):
        with self.assertRaises(ValueError):
            self.room.book("15:00", "14:00", "ไอที")
