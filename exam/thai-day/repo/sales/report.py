"""ยอดขายที่ร้านดูทุกเช้า"""

from collections import Counter


def by_day(sales):
    """ยอดของแต่ละวัน เช่น {"2026-03-05": 1200} เรียงจากวันแรก"""
    totals = Counter()
    for sale in sales:
        totals[sale.at.date().isoformat()] += sale.baht
    return dict(sorted(totals.items()))


def by_month(sales):
    """ยอดของแต่ละเดือน เช่น {"2026-03": 35000} เรียงจากเดือนแรก"""
    totals = Counter()
    for sale in sales:
        totals[f"{sale.at:%Y-%m}"] += sale.baht
    return dict(sorted(totals.items()))


def busiest_hour(sales):
    """ชั่วโมงที่มีคนซื้อบ่อยสุด 0 ถึง 23 ถ้าเท่ากันเอาชั่วโมงที่เช้ากว่า ไม่มีการขายคืน None"""
    counts = Counter(sale.at.hour for sale in sales)
    return min(counts, key=lambda hour: (-counts[hour], hour), default=None)
