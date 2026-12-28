import unittest

from staff.directory import directory
from staff.thai import sort_key


class Hidden(unittest.TestCase):
    def test_every_leading_vowel(self):
        names = ["ไกร", "โกมล", "ขวัญ", "แก้ว", "เกศินี", "กมล", "ใจดี", "จันทร์", "ฉัตร"]
        groups = dict(directory(names))
        self.assertEqual(list(groups), ["ก", "ข", "จ", "ฉ"])
        self.assertEqual(groups["ก"], ["กมล", "เกศินี", "แก้ว", "โกมล", "ไกร"])
        self.assertEqual(groups["จ"], ["จันทร์", "ใจดี"])

    def test_vowels_later_in_a_word(self):
        self.assertEqual(sorted(["นวพล", "นเรศ"], key=sort_key), ["นเรศ", "นวพล"])

    def test_tones_do_not_count(self):
        self.assertEqual(sorted(["กอบ", "ก้อง"], key=sort_key), ["ก้อง", "กอบ"])
        self.assertEqual(sorted(["ป้า", "ปา"], key=sort_key), ["ปา", "ป้า"])
