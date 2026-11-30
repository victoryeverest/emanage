"""Smoke test the single-tenant local edition on http://127.0.0.1:8020.

Phase 1 (--bootstrap): after `bootstrap_local` - auth enforcement, no public
signup, manager login, manager-only pages.
Phase 2 (--full): after `seed_demo` - complete POS sale flow end to end.
"""
import sys

import requests

import os
BASE = os.environ.get("EMANAGE_TEST_BASE", "http://127.0.0.1:8020")
FAILURES = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  [{detail}]" if detail else ""))
    if not ok:
        FAILURES.append(name)


def login(username, password):
    s = requests.Session()
    s.get(BASE + "/users/login/")
    r = s.post(BASE + "/users/login/", data={
        "username": username, "password": password,
        "csrfmiddlewaretoken": s.cookies["csrftoken"]},
        headers={"Referer": BASE + "/users/login/"}, allow_redirects=False)
    assert r.status_code == 302, f"login failed for {username}: {r.status_code}"
    return s


def csrf(s):
    return s.cookies["csrftoken"]


def phase_bootstrap():
    print("== Single-tenant edition: authentication ==")
    anon = requests.Session()
    for path in ["/restaurant/cashier/", "/restaurant/process-payment/",
                 "/restaurant/create-sale/", "/users/choose_section/"]:
        r = anon.get(BASE + path, allow_redirects=False)
        check(f"anon blocked {path}", r.status_code == 302, f"status={r.status_code}")

    print("== Public signup is disabled ==")
    r = anon.get(BASE + "/users/login/")
    check("login page shows no sign-up link", "Create your account" not in r.text)
    r = anon.get(BASE + "/users/signup/", allow_redirects=False)
    check("GET /users/signup/ redirected away", r.status_code == 302 and "/users/login/" in r.headers.get("Location", ""))
    s = requests.Session()
    s.get(BASE + "/users/signup/")
    r = s.post(BASE + "/users/signup/", data={
        "business_name": "Rogue Business", "username": "rogue", "password1": "Rogue#2026x",
        "password2": "Rogue#2026x", "csrfmiddlewaretoken": s.cookies["csrftoken"]},
        headers={"Referer": BASE + "/users/signup/"}, allow_redirects=False)
    check("POST /users/signup/ cannot create a business",
          r.status_code in (301, 302) and "/users/login/" in r.headers.get("Location", ""),
          f"status={r.status_code}")

    print("== Manager account works ==")
    alice = login("alice", "Alice#2026x")
    for path in ["/users/choose_section/", "/restaurant/dashboard/", "/restaurant/menu/",
                 "/restaurant/sales-history/", "/restaurant/stock/",
                 "/restaurant/staff-management/", "/restaurant/report/"]:
        r = alice.get(BASE + path)
        check(f"manager can open {path}", r.status_code == 200, f"status={r.status_code}")

    print("== Staff roles still enforced ==")
    bad = requests.Session()
    bad.get(BASE + "/users/login/")
    bad.post(BASE + "/users/login/", data={
        "username": "alice", "password": "wrong", "csrfmiddlewaretoken": bad.cookies["csrftoken"]},
        headers={"Referer": BASE + "/users/login/"})
    r = bad.get(BASE + "/restaurant/staff-management/")
    check("bad credentials never reach staff page", r.status_code in (200, 302) and "Add User" not in r.text)


def phase_full():
    print("== Full POS sale flow (seeded demo business) ==")
    tunde = login("tunde", "demo1234")
    r = tunde.post(BASE + "/restaurant/create-sale/", data={
        "total_amount": "0", "csrfmiddlewaretoken": csrf(tunde)},
        headers={"Referer": BASE + "/restaurant/waiter/"})
    check("create-sale works", r.status_code == 200, r.text[:80])
    sale_id = r.json()["sale_id"]

    menu = tunde.get(BASE + "/restaurant/get-menu-items/").json()
    check("menu items served", len(menu) >= 5, f"{len(menu)} items")
    total = 0.0
    for m, q in [(menu[0], 2), (menu[1], 1)]:
        r = tunde.post(BASE + "/restaurant/add-sale-item/", data={
            "sale_id": sale_id, "product_id": m["id"], "quantity": str(q),
            "price": str(m["price"]), "csrfmiddlewaretoken": csrf(tunde)},
            headers={"Referer": BASE + "/restaurant/waiter/"})
        check(f"add {m['name']} x{q}", r.status_code == 200 and r.json()["status"] == "success")
        total += float(m["price"]) * q

    r = tunde.post(BASE + "/restaurant/complete-sale/", data={
        "sale_id": sale_id, "csrfmiddlewaretoken": csrf(tunde)},
        headers={"Referer": BASE + "/restaurant/waiter/"})
    check("complete-sale works", r.status_code == 200, r.text[:80])

    cashier = login("cashier", "demo1234")
    r = cashier.post(BASE + "/restaurant/process-payment/", data={
        "sale_id": sale_id, "amount": f"{total:.2f}", "payment_type": "cash",
        "paid_by": "Mrs. Ada Obi", "csrfmiddlewaretoken": csrf(cashier)},
        headers={"Referer": BASE + "/restaurant/cashier/"})
    check("full payment accepted", r.status_code == 200 and r.json().get("success"), r.text[:100])

    hist = cashier.get(BASE + "/restaurant/sales-history/",
                       headers={"x-requested-with": "XMLHttpRequest"})
    row = next((s for s in hist.json().get("sales", []) if s["id"] == sale_id), None)
    check("sale is marked paid", row is not None and row["paid"] is True)

    r = tunde.get(BASE + f"/restaurant/sale/{sale_id}/receipt/")
    check("receipt shows the server-computed total",
          r.status_code == 200 and abs(float(r.json()["total"]) - total) < 0.01,
          f"total={r.json().get('total')} expected={total:.2f}")

    print("== Manager-only actions in single mode ==")
    r = cashier.post(BASE + "/restaurant/process-payment/", data={
        "sale_id": sale_id, "amount": "500", "payment_type": "cash", "paid_by": "Greedy",
        "csrfmiddlewaretoken": csrf(cashier)}, headers={"Referer": BASE + "/restaurant/cashier/"})
    check("payment on already-paid sale rejected", r.status_code == 400, f"status={r.status_code}")


if __name__ == "__main__":
    if "--bootstrap" in sys.argv:
        phase_bootstrap()
    if "--full" in sys.argv:
        phase_full()
    print(f"\n{'ALL SINGLE-TENANT CHECKS PASSED' if not FAILURES else 'FAILURES: ' + str(FAILURES)}")
    sys.exit(1 if FAILURES else 0)
