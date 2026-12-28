import unittest

from crm.customers import Customers, Duplicate


class CustomersTest(unittest.TestCase):
    def setUp(self):
        self.customers = Customers()
        self.customers.add("สมชาย", "081-234-5678")

    def test_find(self):
        self.assertEqual(self.customers.find("0812345678"), "สมชาย")
        self.assertEqual(self.customers.find("081 234 5678"), "สมชาย")
        self.assertIsNone(self.customers.find("089-999-9999"))

    def test_one_owner(self):
        with self.assertRaises(Duplicate):
            self.customers.add("สมหญิง", "081 2345678")

    def test_lines(self):
        self.customers.add("ร้านกาแฟ", "02 665 1234")
        self.assertEqual(self.customers.lines(), ["ร้านกาแฟ 02-665-1234", "สมชาย 081-234-5678"])
