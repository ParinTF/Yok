import unittest

from crm.customers import Customers, Duplicate
from crm.phone import clean, pretty


class Hidden(unittest.TestCase):
    def test_every_way_in_the_documentation(self):
        for written in ("+66 81-234-5678", "+66812345678", "+66 (0)81 234 5678", "0066 81 234 5678",
                        "081-234-5678", "(081) 234-5678"):  # fmt: skip
            self.assertEqual(clean(written), "0812345678", written)
        for written in ("02 665 1234", "(02) 665-1234", "+66 2 665 1234", "0066 2 665 1234"):
            self.assertEqual(clean(written), "026651234", written)

    def test_66_inside_a_number_stays(self):
        self.assertEqual(clean("086-660-0660"), "0866600660")
        self.assertEqual(clean("+66 86 660 0660"), "0866600660")
        self.assertEqual(clean("066-123-4567"), "0661234567")

    def test_the_whole_book(self):
        customers = Customers()
        customers.add("สมชาย", "+66 81 234 5678")
        self.assertEqual(customers.find("081-234-5678"), "สมชาย")
        self.assertEqual(customers.lines(), ["สมชาย 081-234-5678"])
        self.assertEqual(pretty("+66 2 665 1234"), "02-665-1234")
        with self.assertRaises(Duplicate):
            customers.add("สมหญิง", "0812345678")
