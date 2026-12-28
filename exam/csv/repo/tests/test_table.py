import unittest

from export.table import to_csv


class TableTest(unittest.TestCase):
    def test_plain_values(self):
        self.assertEqual(to_csv([["ส้ม", 3], ["มะม่วง", None]]), "ส้ม,3\r\nมะม่วง,\r\n")

    def test_comma(self):
        self.assertEqual(to_csv([["เสื้อ, แดง", 1]]), '"เสื้อ, แดง",1\r\n')
