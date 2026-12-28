import unittest

from shop.products import Products

FILE = "8850123456789, น้ำดื่ม\n 8850999000017 ,ข้าวสาร\n"


class ProductsTest(unittest.TestCase):
    def test_find(self):
        products = Products(FILE)
        self.assertEqual(products.find("8850999000017"), "ข้าวสาร")
        self.assertIsNone(products.find("8850000000000"))

    def test_labels(self):
        expected = [("ข้าวสาร", "8850999000017"), ("น้ำดื่ม", "8850123456789")]
        self.assertEqual(Products(FILE).labels(), expected)
