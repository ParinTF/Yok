"""สัญญาเช่าของหอ

เลขที่สัญญาคือปีกับลำดับ เช่น 2569-001 ลำดับเริ่มใหม่ทุกปี เลขที่ออกไปแล้วพิมพ์อยู่บนกระดาษ จึงห้ามออกซ้ำ
แม้สัญญานั้นจะถูกลบไปแล้ว
"""


class Contracts:
    def __init__(self):
        self._all = {}
        self._given = {}  # ลำดับล่าสุดที่ออกไปของแต่ละปี

    def create(self, tenant, year):
        """ทำสัญญาใหม่ คืนเลขที่สัญญา"""
        return self._add(year, tenant, None)

    def renew(self, number, year):
        """ต่อสัญญาเป็นของปีใหม่ สัญญาเดิมยังเก็บไว้ คืนเลขที่ใหม่"""
        return self._add(year, self._all[number]["tenant"], number)

    def _add(self, year, tenant, old):
        self._given[year] = self._given.get(year, 0) + 1
        number = f"{year}-{self._given[year]:03}"
        self._all[number] = {"tenant": tenant, "from": old}
        return number

    def delete(self, number):
        del self._all[number]

    def tenant(self, number):
        return self._all[number]["tenant"]

    def numbers(self):
        return sorted(self._all)
