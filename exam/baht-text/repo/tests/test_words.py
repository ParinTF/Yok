import unittest

from receipt.words import baht


class WordsTest(unittest.TestCase):
    def test_single_digits(self):
        self.assertEqual(baht(1), "หนึ่งบาทถ้วน")
        self.assertEqual(baht(9), "เก้าบาทถ้วน")

    def test_larger_amounts(self):
        self.assertEqual(baht(350), "สามร้อยห้าสิบบาทถ้วน")
        self.assertEqual(baht(4005), "สี่พันห้าบาทถ้วน")

    def test_zero(self):
        self.assertEqual(baht(0), "ศูนย์บาทถ้วน")
