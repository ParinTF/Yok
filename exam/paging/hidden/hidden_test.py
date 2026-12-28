import unittest

from catalog.paging import page, page_count


class Hidden(unittest.TestCase):
    def test_page_count(self):
        totals = (0, 1, 9, 10, 11, 20, 21, 30)
        self.assertEqual([page_count(total) for total in totals], [1, 1, 1, 1, 2, 2, 3, 3])

    def test_pages(self):
        items = list(range(21))
        self.assertEqual(page(items, 3), [20])
        self.assertEqual(page(items, 99), [20])
        self.assertEqual(page(list(range(20)), 99), list(range(10, 20)))
