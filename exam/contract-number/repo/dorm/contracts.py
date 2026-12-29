"""สัญญาเช่าของหอ

เลขที่สัญญาคือปีกับลำดับ เช่น 2569-001 ลำดับเริ่มใหม่ทุกปี เลขที่ออกไปแล้วพิมพ์อยู่บนกระดาษ จึงห้ามออกซ้ำ
แม้สัญญานั้นจะถูกลบไปแล้ว
"""


class Contracts:
    def __init__(self):
        self._all = {}

    def create(self, tenant, year):
        """ทำสัญญาใหม่ คืนเลขที่สัญญา"""
        count = sum(number.startswith(f"{year}-") for number in self._all)
        number = f"{year}-{count + 1:03}"
        self._all[number] = {"tenant": tenant, "from": None}
        return number

    def renew(self, number, year):
        """ต่อสัญญาเป็นของปีใหม่ สัญญาเดิมยังเก็บไว้ คืนเลขที่ใหม่"""
        old = self._all[number]
        count = len([one for one in self._all if one.split("-")[0] == str(year)])
        new = f"{year}-{count + 1:03}"
        self._all[new] = {"tenant": old["tenant"], "from": number}
        return new

    def delete(self, number):
        del self._all[number]

    def tenant(self, number):
        return self._all[number]["tenant"]

    def numbers(self):
        return sorted(self._all)
