import unittest

from staff.directory import directory, initial


class DirectoryTest(unittest.TestCase):
    def test_groups(self):
        names = ["สมชาย", "กมล", "มานี", "กฤษณ์", "สมศรี"]
        expected = [("ก", ["กมล", "กฤษณ์"]), ("ม", ["มานี"]), ("ส", ["สมชาย", "สมศรี"])]
        self.assertEqual(directory(names), expected)

    def test_initial(self):
        self.assertEqual([initial("เกศินี"), initial("ใจดี"), initial("สมชาย")], ["ก", "จ", "ส"])
