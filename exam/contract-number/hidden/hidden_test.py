import unittest

from dorm.contracts import Contracts


class Hidden(unittest.TestCase):
    def setUp(self):
        self.contracts = Contracts()
        for tenant in ("ก้อย", "ต้น", "ฝน"):
            self.contracts.create(tenant, 2569)

    def test_a_deleted_one_in_the_middle(self):
        self.contracts.delete("2569-002")
        self.assertEqual(self.contracts.create("ใหม่", 2569), "2569-004")
        self.assertEqual(self.contracts.tenant("2569-003"), "ฝน")

    def test_a_deleted_last_one_is_not_given_out_again(self):
        self.contracts.delete("2569-003")
        self.assertEqual(self.contracts.create("ใหม่", 2569), "2569-004")

    def test_all_deleted(self):
        for number in self.contracts.numbers():
            self.contracts.delete(number)
        self.assertEqual(self.contracts.create("ใหม่", 2569), "2569-004")

    def test_renewing_after_deleting(self):
        first = self.contracts.renew("2569-001", 2570)
        self.contracts.renew("2569-002", 2570)
        self.contracts.delete(first)
        self.assertEqual(self.contracts.renew("2569-003", 2570), "2570-003")
        self.assertEqual(self.contracts.tenant("2570-002"), "ต้น")
        self.assertEqual(self.contracts.create("ใหม่", 2570), "2570-004")

    def test_other_years_do_not_matter(self):
        self.contracts.delete("2569-001")
        self.assertEqual(self.contracts.create("ใหม่", 2571), "2571-001")
