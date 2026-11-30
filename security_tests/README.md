# Security Test Suite

Automated attack checks that prove the POS is hardened against the most
common web application attacks. Run them after every change and before every
deployment.

## What is covered (44 checks)

| Area | Checks |
| --- | --- |
| Authentication | no anonymous access to any business page or API (GET + POST), invalid logins rejected, admin site protected |
| CSRF | state-changing endpoints (payment, sale creation) reject requests without the CSRF token |
| Money integrity | client-submitted prices ignored (server recomputes), negative / zero / invalid payments rejected, partial payments never mark a sale paid, sales marked paid only when fully covered, double payment rejected, discount abuse blocked (over-total, negative, 150%) |
| Tenant isolation | cross-tenant access to receipts, order details, open tickets, payments and menu items blocked (IDOR), staff/menu/sales listings never leak other businesses |
| Roles | waiters cannot record payments or apply discounts, staff management and comp (complimentary) orders are manager-only, audit reports manager-only |
| Input validation | quantity 0 / negative / absurd rejected, XSS payloads stored as text and never execute |
| Information disclosure | session cookies carry HttpOnly + SameSite, error responses never leak stack traces |

## Run the suite (multi-tenant edition)

```bash
bash security_tests/run_all.sh
```

The script resets the demo database, seeds a second "rival" business, starts a
local server and fires all 44 checks at it. Expected result:

```
44/44 checks passed
```

## Run the single-tenant smoke test

Start the local edition first (`run_local.sh`), then:

```bash
python3 security_tests/smoke_single.py --bootstrap --full
```

(Or set `EMANAGE_TEST_BASE` if the server runs on a different address.)

## Latest official run

`results-44of44-latest.json` (git-ignored, produced on your machine by `run_all.sh`) holds the results of the latest full run:

- 44 of 44 checks passed
- Date: 2026-11-30
- Target: eManage POS (multi-tenant edition), Django 5.1.4
