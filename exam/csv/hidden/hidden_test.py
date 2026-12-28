import csv
import io
import unittest

from export.table import to_csv


class Hidden(unittest.TestCase):
    def test_everything_comes_back(self):
        rows = [
            ['ทีวี 32"', "1"], ['"พิเศษ"', "2"], ['ก,"ข"', "3"], ["บรรทัด\nใหม่", "4"],
            ["ขึ้น\r\nบรรทัด", "5"], ["ธรรมดา", ""],
        ]  # fmt: skip
        self.assertEqual(list(csv.reader(io.StringIO(to_csv(rows), newline=""))), rows)

    def test_plain_values_are_not_quoted(self):
        self.assertEqual(to_csv([["ส้ม", 3]]), "ส้ม,3\r\n")
