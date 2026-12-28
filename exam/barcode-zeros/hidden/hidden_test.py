import unittest

from shop.products import Products

FILE = "0012345678905,สบู่\n8850123456789,น้ำดื่ม\n0451,กล้วย\n451,ส้ม\n"


class Hidden(unittest.TestCase):
    def setUp(self):
        self.products = Products(FILE)

    def test_found(self):
        self.assertEqual(self.products.find("0012345678905"), "สบู่")
        self.assertEqual(self.products.find("8850123456789"), "น้ำดื่ม")

    def test_labels_can_be_scanned(self):
        self.assertIn(("สบู่", "0012345678905"), self.products.labels())
        for name, code in self.products.labels():
            self.assertEqual(self.products.find(code), name)

    def test_zeros_make_another_code(self):
        self.assertEqual((self.products.find("0451"), self.products.find("451")), ("กล้วย", "ส้ม"))
        self.assertEqual(len(self.products.labels()), 4)

    def test_anything_can_be_scanned(self):
        self.assertIsNone(self.products.find("https://example.com"))
