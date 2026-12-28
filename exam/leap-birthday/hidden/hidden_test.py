import unittest
from datetime import date

from members.birthday import age, gift_period, next_birthday
from members.page import member_page

BORN = date(2000, 2, 29)


class Hidden(unittest.TestCase):
    def test_years_without_the_day(self):
        self.assertEqual(next_birthday(BORN, date(2026, 12, 28)), date(2027, 2, 28))
        self.assertEqual(next_birthday(BORN, date(2027, 2, 28)), date(2027, 2, 28))
        self.assertEqual(next_birthday(BORN, date(2027, 3, 1)), date(2028, 2, 29))

    def test_years_with_the_day(self):
        self.assertEqual(next_birthday(BORN, date(2028, 2, 28)), date(2028, 2, 29))
        self.assertEqual((age(BORN, date(2028, 2, 28)), age(BORN, date(2028, 2, 29))), (27, 28))

    def test_age_grows_on_the_day_that_counts(self):
        self.assertEqual((age(BORN, date(2027, 2, 27)), age(BORN, date(2027, 2, 28))), (26, 27))

    def test_page_and_gift(self):
        self.assertTrue(gift_period(BORN, date(2027, 2, 21)))
        self.assertFalse(gift_period(BORN, date(2027, 3, 8)))
        page = member_page("ปิติ", BORN, date(2027, 2, 28))
        self.assertEqual(page, "ปิติ อายุ 27 ปี\nวันเกิดครั้งถัดไป 28 ก.พ. 2570\nใช้สิทธิ์วันเกิดได้ตอนนี้")
