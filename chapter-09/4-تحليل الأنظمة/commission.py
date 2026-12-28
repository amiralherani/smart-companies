# عمولات المبيعات - كتبه موظف غادر الشركة - لا تلمسه
import csv, sys
F = sys.argv[1] if len(sys.argv) > 1 else "مبيعات ديسمبر.csv"
M = "12"
t, r = {}, {}
for x in csv.DictReader(open(F, encoding="utf-8-sig")):
    d = x["التاريخ"]
    if d[5:7] != M or not d[8:10] < "31":
        continue
    a = float(x["المبلغ"]); n = x["البائع"]
    if int(x["الخصم ٪"]) > 5:
        continue
    if x["مرتجع"] == "نعم" and x["الدفع"] == "بطاقة":
        continue
    t[n] = t.get(n, 0) + a
    p = 0.03
    if n == "رامي":
        p = 0.045
    r[n] = r.get(n, 0) + int(a * p)
for n in t:
    if t[n] > 60000:
        r[n] += 500
    print(n, round(t[n], 2), r[n])
