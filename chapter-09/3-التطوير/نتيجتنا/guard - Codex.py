"""فحص المبيعات وإخراج التنبيهات بصيغة CSV."""

import csv
import sys
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal


HEADER = "النوع,التاريخ_من,التاريخ_إلى,الفرع,عدد_الأسطر,المبلغ_المتأثر,الشرح".split(",")
PRICES = {"مكتب": 320, "كرسي": 145, "خزانة": 210, "رف": 85, "مصباح": 40}
BRANCHES = ("الشمال", "الجنوب", "المتجر")
DAY = timedelta(days=1)


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            row["التاريخ"] = date.fromisoformat(row["التاريخ"])
            yield row


def outages(first, last, active, holidays):
    for branch in BRANCHES:
        start = None
        for offset in range((last - first).days + 1):
            day = first + offset * DAY
            closed = branch != "المتجر" and (day.weekday() == 6 or day in holidays)
            if not closed and (day, branch) not in active:
                if start is None:
                    start = day
            elif start is not None:
                yield "انقطاع", start, day - DAY, branch, 0, 0, "لا مبيعات في أيام عمل"
                start = None
        if start is not None:
            yield "انقطاع", start, last, branch, 0, 0, "لا مبيعات في أيام عمل"


def alerts(rows, holidays):
    if not rows:
        return
    seen = set()
    active = set()
    daily = defaultdict(list)
    batches = defaultdict(list)
    for row in rows:
        day, branch = row["التاريخ"], row["الفرع"]
        active.add((day, branch))
        order, item = row["رقم الطلب"], row["الصنف"]
        amount = Decimal(row["المبلغ"])
        if order in seen:
            daily["تكرار", day, branch].append(amount)
        elif item == "كرسي" and row["الدفعة"]:
            batches[row["الدفعة"]].append(row)
        seen.add(order)

        if item in PRICES:
            difference = abs(Decimal(row["سعر الوحدة"]) - PRICES[item])
            if difference:
                daily["سعر", day, branch].append(difference * Decimal(row["الكمية"]))
        if row["الدفع"] == "بطاقة":
            difference = abs(Decimal(row["رسوم البطاقة"]) - amount * Decimal("0.02"))
            if difference > Decimal("0.01"):
                daily["رسوم", day, branch].append(difference)

    reasons = {"تكرار": "أسطر زائدة لأرقام طلبات سابقة",
               "سعر": "سعر الوحدة يخالف السعر المعتمد",
               "رسوم": "فرق رسوم البطاقة يتجاوز سنتًا"}
    for (kind, day, branch), values in daily.items():
        yield kind, day, day, branch, len(values), f"{sum(values):.2f}", reasons[kind]

    yield from outages(rows[0]["التاريخ"], rows[-1]["التاريخ"], active, holidays)
    for batch, chairs in batches.items():
        count = len(chairs)
        returned = sum(row["مرتجع"] == "نعم" for row in chairs)
        if count >= 30 and returned * 100 > count * 8:
            branches = "، ".join(sorted({row["الفرع"] for row in chairs}))
            yield ("مرتجع", chairs[0]["التاريخ"], chairs[-1]["التاريخ"], branches,
                   returned, 0, f"الدفعة {batch}: {returned} طلبًا مرتجعًا من {count}")


def main(sales, calendar, output):
    rows = sorted(read_csv(sales), key=lambda row: row["التاريخ"])
    holidays = {row["التاريخ"] for row in read_csv(calendar)
                if row["الحدث"].lstrip().startswith("إجازة")}
    with open(output, "w", encoding="utf-8-sig", newline="") as target:
        writer = csv.writer(target)
        writer.writerow(HEADER)
        writer.writerows(alerts(rows, holidays))


if __name__ == "__main__":
    main(*sys.argv[1:])
