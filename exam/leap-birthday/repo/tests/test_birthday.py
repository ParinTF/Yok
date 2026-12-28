import unittest
from datetime import date

from members.birthday import age, gift_period, next_birthday
from members.page import member_page

BORN = date(1998, 8, 12)


class BirthdayTest(unittest.TestCase):
    def test_next_birthday(self):
        self.assertEqual(next_birthday(BORN, date(2026, 5, 1)), date(2026, 8, 12))
        self.assertEqual(next_birthday(BORN, date(2026, 8, 12)), date(2026, 8, 12))
        self.assertEqual(next_birthday(BORN, date(2026, 8, 13)), date(2027, 8, 12))

    def test_age(self):
        self.assertEqual(age(BORN, date(2026, 8, 11)), 27)
        self.assertEqual(age(BORN, date(2026, 8, 12)), 28)

    def test_gift_period(self):
        self.assertTrue(gift_period(BORN, date(2026, 8, 5)))
        self.assertFalse(gift_period(BORN, date(2026, 8, 20)))
        self.assertTrue(gift_period(date(1990, 1, 3), date(2026, 12, 30)))

    def test_page(self):
        page = member_page("มานี", BORN, date(2026, 8, 13))
        self.assertIn("มานี อายุ 28 ปี\nวันเกิดครั้งถัดไป 12 ส.ค. 2570\nใช้สิทธิ์", page)
