import unittest

from receipt.words import baht


class Hidden(unittest.TestCase):
    def test_every_special_case(self):
        expected = {
            1: "หนึ่ง", 10: "สิบ", 11: "สิบเอ็ด", 12: "สิบสอง", 20: "ยี่สิบ", 21: "ยี่สิบเอ็ด",
            31: "สามสิบเอ็ด", 101: "หนึ่งร้อยเอ็ด", 110: "หนึ่งร้อยสิบ", 121: "หนึ่งร้อยยี่สิบเอ็ด",
            211: "สองร้อยสิบเอ็ด", 1000: "หนึ่งพัน", 210211: "สองแสนหนึ่งหมื่นสองร้อยสิบเอ็ด",
        }  # fmt: skip
        for amount, words in expected.items():
            self.assertEqual(baht(amount), words + "บาทถ้วน", amount)
