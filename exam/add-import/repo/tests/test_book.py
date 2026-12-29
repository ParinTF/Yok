import unittest

from members.book import Book


class BookTest(unittest.TestCase):
    def test_one_phone_is_one_person(self):
        book = Book()
        book.add("ก้อย", "081-234-5678")
        self.assertEqual((book.find("0812345678"), book.find("0899999999"), len(book)), ("ก้อย", None, 1))
        with self.assertRaises(KeyError):
            book.add("ต้น", "081 234 5678")
