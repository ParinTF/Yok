import unittest

from dorm.contracts import Contracts


class ContractsTest(unittest.TestCase):
    def test_numbers_start_again_every_year(self):
        contracts = Contracts()
        made = [contracts.create("ก้อย", 2569), contracts.create("ต้น", 2569), contracts.create("ฝน", 2570)]
        self.assertEqual(made, ["2569-001", "2569-002", "2570-001"])

    def test_renewing_keeps_the_old_one(self):
        contracts = Contracts()
        new = contracts.renew(contracts.create("ก้อย", 2569), 2570)
        self.assertEqual((new, contracts.tenant(new)), ("2570-001", "ก้อย"))
        self.assertEqual(contracts.numbers(), ["2569-001", "2570-001"])
