"""الحارس: python guard.py ملف_المبيعات.csv تقويم_الأحداث.csv تنبيهات.csv"""
import csv
import sys
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

PRICES = {"مكتب": 320, "كرسي": 145, "خزانة": 210, "رف": 85, "مصباح": 40}
BRANCHES = ["الشمال", "الجنوب", "المتجر"]
STORE = "المتجر"  # يعمل يوم الأحد وفي الإجازات
FEE_RATE = Decimal("0.02")
CENT = Decimal("0.01")
RETURN_LIMIT = Decimal("0.08")
MIN_ORDERS = 30
HEADER = ["النوع", "التاريخ_من", "التاريخ_إلى", "الفرع", "عدد_الأسطر", "المبلغ_المتأثر", "الشرح"]


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def daily_alerts(kind, found, note):
    """سطر واحد لكل يوم وفرع. found: قائمة (سطر المبيعات، المبلغ المتأثر)."""
    groups = defaultdict(list)
    for row, amount in found:
        groups[row["التاريخ"], row["الفرع"]].append(amount)
    return [[kind, day, day, branch, len(amounts), sum(amounts), note]
            for (day, branch), amounts in sorted(groups.items())]


def duplicates(sales):
    seen, extra = set(), []
    for row in sales:
        if row["رقم الطلب"] in seen:
            extra.append((row, Decimal(row["المبلغ"])))
        seen.add(row["رقم الطلب"])
    return daily_alerts("تكرار", extra, "أسطر زائدة برقم طلب سبق ظهوره")


def wrong_prices(sales):
    found = []
    for row in sales:
        diff = Decimal(row["سعر الوحدة"]) - PRICES[row["الصنف"]]
        if diff:
            found.append((row, abs(diff) * Decimal(row["الكمية"])))
    return daily_alerts("سعر", found, "سعر الوحدة غير السعر المعتمد")


def wrong_fees(sales):
    found = []
    for row in sales:
        if row["الدفع"] == "بطاقة":
            diff = abs(Decimal(row["رسوم البطاقة"]) - Decimal(row["المبلغ"]) * FEE_RATE)
            if diff > CENT:
                found.append((row, diff))
    return daily_alerts("رسوم", found, "رسوم البطاقة ليست 2٪ من المبلغ")


def outages(sales, events):
    if not sales:
        return []
    holidays = {date.fromisoformat(e["التاريخ"]) for e in events if e["الحدث"].startswith("إجازة")}
    sold = {(date.fromisoformat(r["التاريخ"]), r["الفرع"]) for r in sales}
    days = [day for day, _ in sold]
    first, last = min(days), max(days)

    alerts = []
    for branch in BRANCHES:
        run = []  # أيام الانقطاع المتتالية
        for n in range((last - first).days + 2):  # يوم إضافي لإغلاق آخر سلسلة
            day = first + timedelta(n)
            closed = branch != STORE and (day.weekday() == 6 or day in holidays)
            if day <= last and not closed and (day, branch) not in sold:
                run.append(day)
            elif run:
                alerts.append(["انقطاع", run[0], run[-1], branch, 0, 0,
                               "لا مبيعات في أيام كان يجب أن يعمل فيها الفرع"])
                run = []
    return alerts


def returns(sales):
    batches = defaultdict(list)
    for row in sales:
        if row["الصنف"] == "كرسي" and row["الدفعة"]:
            batches[row["الدفعة"]].append(row)

    alerts = []
    for batch, rows in sorted(batches.items()):
        orders = {r["رقم الطلب"] for r in rows}
        returned = {r["رقم الطلب"] for r in rows if r["مرتجع"] == "نعم"}
        if len(orders) >= MIN_ORDERS and Decimal(len(returned)) / len(orders) > RETURN_LIMIT:
            days = [r["التاريخ"] for r in rows]
            branches = " + ".join(sorted({r["الفرع"] for r in rows}))
            note = f"دفعة {batch}: {len(returned)} طلبًا مرتجعًا من {len(orders)}"
            alerts.append(["مرتجع", min(days), max(days), branches, len(rows), 0, note])
    return alerts


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sales_path, events_path, output_path = sys.argv[1:]
    sales, events = read_csv(sales_path), read_csv(events_path)
    alerts = (duplicates(sales) + wrong_prices(sales) + outages(sales, events)
              + wrong_fees(sales) + returns(sales))
    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        writer.writerows(alerts)


if __name__ == "__main__":
    main()
