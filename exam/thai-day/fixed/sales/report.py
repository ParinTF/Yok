"""ยอดขายที่ร้านดูทุกเช้า"""

from collections import Counter

from .store import THAI


def by_day(sales):
    """ยอดของแต่ละวัน เช่น {"2026-03-05": 1200} เรียงจากวันแรก"""
    return _totals(sales, "%Y-%m-%d")


def by_month(sales):
    """ยอดของแต่ละเดือน เช่น {"2026-03": 35000} เรียงจากเดือนแรก"""
    return _totals(sales, "%Y-%m")


def busiest_hour(sales):
    """ชั่วโมงที่มีคนซื้อบ่อยสุด 0 ถึง 23 ถ้าเท่ากันเอาชั่วโมงที่เช้ากว่า ไม่มีการขายคืน None"""
    counts = Counter(sale.at.astimezone(THAI).hour for sale in sales)
    return min(counts, key=lambda hour: (-counts[hour], hour), default=None)


def _totals(sales, period):
    totals = Counter()
    for sale in sales:
        totals[sale.at.astimezone(THAI).strftime(period)] += sale.baht
    return dict(sorted(totals.items()))
