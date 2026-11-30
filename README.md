# eManage POS

A universal point-of-sale application for small businesses — restaurant,
arcade and cosmetics-shop sections out of the box, with roles (Manager /
Cashier / Waiter), dine-in table service, stock/recipe management, receipts,
sales history and audit reports.

Built on Django 5.1. One code base, two editions:

| Edition | Use case | Sign-up | Database |
| --- | --- | --- | --- |
| **Multi-tenant (default)** | One installation serves many independent businesses (SaaS) | Each business self-registers on the sign-up page | `db.sqlite3` |
| **Single-tenant (local)** | One business on one machine, works offline | Disabled — the manager creates staff inside the app | `db_local.sqlite3` |

The edition is selected with `EMANAGE_MODE=single|multi` (environment variable,
or a `.emanage-mode` marker file next to `manage.py`; default: `multi`).

## Quick start — single-business local edition

```bash
pip install -r requirements.txt
python manage.py bootstrap_local --business "Mama's Kitchen" \
    --manager alice --password 'StrongPass#1'
python manage.py runserver
```

Then open http://127.0.0.1:8000 and sign in as the manager you just created.
No sign-up page exists in this edition; staff accounts are created from
**Staff Management** inside the app.

Or double-click `run_local.bat` (Windows) / `bash run_local.sh` (macOS/Linux) —
the script creates a virtualenv, installs dependencies, seeds a demo
restaurant and serves the app with waitress.

### Demo data (for trying things out)

```bash
python manage.py seed_demo
```

Seeds the demo business **Lekki Lounge & Grill**: logins `manager`, `cashier`,
`tunde`, `amaka` — password `demo1234` for all. (Running it resets the demo
dataset: existing businesses and staff are replaced.)

## Quick start — multi-tenant edition

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py runserver
```

Open http://127.0.0.1:8000, register a business on the sign-up page, and the
owner account logs straight into the dashboard. Every business only ever sees
its own data (tenant isolation is enforced in the ORM layer and covered by the
automated attack suite below).

## Roles

| Login | Can do |
| --- | --- |
| Manager | everything: menu, stock, recipes, tables, staff, reports, audit |
| Cashier | take payments, receipts, end-of-day |
| Waiter | create orders at tables, view own order history |
| Platform admin (superuser) | cross-business dashboard and Django admin at `/admin/` |

## Security test suite

44 automated attack checks — authentication, CSRF, money integrity, tenant
isolation (IDOR), role enforcement, input validation, information disclosure:

```bash
bash security_tests/run_all.sh                       # multi-tenant edition
python3 security_tests/smoke_single.py --bootstrap --full   # local edition
```

See `security_tests/README.md` for the full matrix.

## Project layout

```
Resturant/      POS core: menu, stock, sales, payments, receipts, dashboard
users/          accounts, roles, sign-in, business sign-up
tenants/        multi-tenant model
dashboard/      static assets (theme)
emanagement/    settings, middleware, urls
templates/      role-aware templates
security_tests/ automated attack suite
```

## Deployment notes

- Never run with `DJANGO_DEBUG=1` in production.
- Set `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS` and a real database
  (PostgreSQL recommended) in production — see the comments in
  `emanagement/settings.py`.
- Serve with waitress: `waitress-serve --listen=0.0.0.0:8000 emanagement.wsgi:application`.
