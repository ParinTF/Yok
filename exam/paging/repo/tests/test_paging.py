import unittest

from catalog.paging import page, page_count


class PagingTest(unittest.TestCase):
    def test_nothing_to_show(self):
        self.assertEqual(page_count(0), 1)
        self.assertEqual(page([], 1), [])

    def test_full_pages(self):
        self.assertEqual(page_count(30), 3)
        self.assertEqual(page(list(range(30)), 3), list(range(20, 30)))
