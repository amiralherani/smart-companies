"""اختبارات قبول الحارس من واجهة سطر الأوامر."""
import csv
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
import unittest


SALES = "سطر,رقم الطلب,التاريخ,الفرع,الصنف,الدفعة,الكمية,سعر الوحدة,الخصم ٪,المبلغ,الدفع,رسوم البطاقة,الصافي,مرتجع"
EVENTS = "التاريخ,الحدث,وافق عليه"
ALERTS = "النوع,التاريخ_من,التاريخ_إلى,الفرع,عدد_الأسطر,المبلغ_المتأثر,الشرح"
NORTH, SOUTH, STORE = "الشمال", "الجنوب", "المتجر"
DAY = "2026-10-05"
HOLIDAY = "إجازة رسمية: الفرعان مغلقان والمتجر يعمل"
PRICES = {"مكتب": 320, "كرسي": 145, "خزانة": 210, "رف": 85, "مصباح": 40}


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.sales = []
        self.events = []

    def sell(self, branch, day=DAY, item="مصباح", *, order=None, batch="",
             qty=1, price=None, discount=0, fee=None, returned=False):
        n = len(self.sales) + 1
        unit = PRICES[item] if price is None else price
        amount = Decimal(unit) * qty * (100 - discount) / 100
        payment = "نقد" if fee is None else "بطاقة"
        charge = Decimal(fee or 0)
        self.sales.append([n, order or f"S{n:05}", day, branch, item, batch,
                           qty, unit, discount, amount, payment, charge,
                           amount - charge, "نعم" if returned else "لا"])

    def trading_day(self, day=DAY, absent=()):
        for branch in (NORTH, SOUTH, STORE):
            if branch not in absent:
                self.sell(branch, day)

    def alerts(self):
        tmp = Path(__file__).resolve().parent / f"guard-test-{uuid4().hex}"
        tmp.mkdir()
        self.addCleanup(tmp.rmdir)
        for name in ("مبيعات.csv", "تقويم.csv", "تنبيهات.csv"):
            self.addCleanup((tmp / name).unlink, missing_ok=True)
        return self.run_guard(tmp)

    def run_guard(self, tmp):
        sales, events, out = [Path(tmp) / name for name in
                              ("مبيعات.csv", "تقويم.csv", "تنبيهات.csv")]
        for path, header, rows in ((sales, SALES, self.sales),
                                   (events, EVENTS, self.events)):
            with path.open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header.split(","))
                writer.writerows(rows)
        proc = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("guard.py").resolve()),
             sales, events, out], cwd=tmp, capture_output=True, timeout=15)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors="replace"))
        with out.open(encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            self.assertEqual(reader.fieldnames, ALERTS.split(","))
            return list(reader)

    def only(self, kind, amount=0, branch=None, start=DAY, end=DAY):
        alerts = self.alerts()
        self.assertEqual(len(alerts), 1, alerts)
        row = alerts[0]
        self.assertEqual(row["النوع"], kind)
        self.assertEqual(Decimal(row["المبلغ_المتأثر"]), Decimal(amount))
        if branch:
            self.assertEqual(row["الفرع"], branch)
            self.assertEqual((row["التاريخ_من"], row["التاريخ_إلى"]), (start, end))
        return row

    def test_empty_sales_with_headers(self):
        self.assertEqual(self.alerts(), [])

    def test_last_supported_date(self):
        self.trading_day("9999-12-31")
        self.assertEqual(self.alerts(), [])

    def test_sale_before_holiday_is_a_workday(self):
        self.events.append((DAY, "يوم التخفيضات قبل إجازة الشتاء", "منى"))
        self.sell(STORE)
        self.assertCountEqual(
            [(row["النوع"], row["الفرع"], row["التاريخ_من"], row["التاريخ_إلى"])
             for row in self.alerts()],
            [("انقطاع", branch, DAY, DAY) for branch in (NORTH, SOUTH)])

    def test_clean_week(self):
        for i in range(7):
            day = date.fromisoformat(DAY) + timedelta(days=i)
            self.trading_day(day.isoformat(), (NORTH, SOUTH) if i == 6 else ())
        self.assertEqual(self.alerts(), [])

    def test_duplicate_extras_grouped_by_day_and_branch(self):
        self.trading_day()
        for order in ("A", "B", "A", "A", "B"):
            self.sell(NORTH, order=order)
        row = self.only("تكرار", 120, NORTH)
        self.assertEqual(int(row["عدد_الأسطر"]), 3)

    def test_similar_orders_with_distinct_ids(self):
        self.trading_day()
        for order in ("S001", "S010", "S100"):
            self.sell(NORTH, order=order)
        self.assertEqual(self.alerts(), [])

    def test_duplicate_days_later(self):
        for day in (DAY, "2026-10-06", "2026-10-07"):
            self.trading_day(day)
        self.sell(SOUTH, DAY, order="X")
        self.sell(SOUTH, "2026-10-07", order="X")
        self.only("تكرار", 40, SOUTH, "2026-10-07", "2026-10-07")

    def test_wrong_unit_price(self):
        self.trading_day()
        self.sell(STORE, item="خزانة", price=215)
        self.only("سعر", 5, STORE)

    def test_all_approved_prices(self):
        self.trading_day()
        for item in PRICES:
            self.sell(STORE, item=item, qty=3, batch="B-16" if item == "كرسي" else "")
        self.assertEqual(self.alerts(), [])

    def test_approved_discounts(self):
        for day in ("2026-11-27", "2026-12-03"):
            self.trading_day(day)
        for i in range(1, 6):
            day = date(2026, 11, 27) + timedelta(days=i)
            self.trading_day(day.isoformat(), (NORTH, SOUTH) if day.weekday() == 6 else ())
        self.events = [
            ("2026-11-27", "يوم التخفيضات في المتجر: خصم 15٪ على كل الأصناف", "منى"),
            ("2026-12-03", "عقد مدرسة النور: 120 مكتبًا بخصم 5٪ من فرع الشمال", "منى")]
        self.sell(STORE, "2026-11-27", discount=15, fee="0.68")
        self.sell(NORTH, "2026-12-03", "مكتب", qty=120, discount=5)
        self.assertEqual(self.alerts(), [])

    def test_consecutive_outage_across_year(self):
        self.trading_day("2026-12-30")
        self.trading_day("2026-12-31", (STORE,))
        self.events.append(("2027-01-01", HOLIDAY, "منى"))
        self.trading_day("2027-01-02")
        self.only("انقطاع", 0, STORE, "2026-12-31", "2027-01-01")

    def test_holiday_branches_closed(self):
        self.events.append(("2026-12-25", HOLIDAY, "منى"))
        self.trading_day("2026-12-24")
        self.sell(STORE, "2026-12-25")
        self.trading_day("2026-12-26")
        self.assertEqual(self.alerts(), [])

    def test_branch_absent_entirely(self):
        self.trading_day(absent=(SOUTH,))
        self.only("انقطاع", 0, SOUTH)

    def test_fee_two_cents_short(self):
        self.trading_day()
        self.sell(NORTH, fee="0.78")
        self.only("رسوم", "0.02", NORTH)

    def test_fee_one_cent_tolerance(self):
        self.trading_day()
        for fee in ("0.79", "0.80", "0.81"):
            self.sell(STORE, fee=fee)
        self.assertEqual(self.alerts(), [])

    def chairs(self, count, returns, batch="B-16"):
        for i in range(count):
            self.sell(STORE, item="كرسي", batch=batch, returned=i < returns)

    def test_returns_at_minimum_batch_size(self):
        self.trading_day()
        self.chairs(30, 3)
        self.only("مرتجع")

    def test_exactly_eight_percent(self):
        self.trading_day()
        self.chairs(50, 4)
        self.assertEqual(self.alerts(), [])

    def test_small_batches_stay_separate(self):
        self.trading_day()
        self.chairs(29, 4)
        self.chairs(10, 1, "B-17")
        self.assertEqual(self.alerts(), [])


if __name__ == "__main__":
    unittest.main()
