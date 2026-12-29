import unittest

from members.book import Book


class Hidden(unittest.TestCase):
    def setUp(self):
        self.book = Book()
        self.book.add("ก้อย", "0812345678")

    def test_adds_everybody_new(self):
        self.assertEqual(self.book.load("name,phone\nต้น,0820000001\nฝน,082-000-0002\n"), 2)
        self.assertEqual((self.book.find("082-000-0001"), self.book.find("0820000002"), len(self.book)), ("ต้น", "ฝน", 3))

    def test_the_same_phone_is_skipped(self):
        text = "name,phone\nคนอื่น,081-234-5678\nต้น,0820000001\nต้นอีกที,082 000 0001\n"
        self.assertEqual(self.book.load(text), 1)
        self.assertEqual((self.book.find("0812345678"), self.book.find("0820000001"), len(self.book)), ("ก้อย", "ต้น", 2))

    def test_names_with_commas(self):
        self.assertEqual(self.book.load('name,phone\n"ร้าน ก, ข",0820000001\n'), 1)
        self.assertEqual(self.book.find("0820000001"), "ร้าน ก, ข")

    def test_a_bad_line_adds_nobody(self):
        for bad in ("ฝน,", ",0820000002", "  ,0820000002"):
            with self.assertRaisesRegex(ValueError, "3"):
                self.book.load(f"name,phone\nต้น,0821111111\n{bad}\nนก,0829999999\n")
            self.assertEqual((len(self.book), self.book.find("0821111111")), (1, None))

    def test_only_a_header(self):
        self.assertEqual((self.book.load("name,phone\n"), len(self.book)), (0, 1))
