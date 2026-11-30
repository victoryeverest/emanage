#!/bin/bash
# Start eManage POS (single-business local edition).
#
# - creates a virtualenv on first run and installs dependencies
# - prepares the local database (a demo restaurant ships with the package)
# - collects static files
# - serves the app with waitress on http://0.0.0.0:8000
#
# Stop with Ctrl+C.
set -e
cd "$(dirname "$0")"
export EMANAGE_MODE=single

# --- virtualenv + dependencies (first run only) ---
if [ ! -d venv ]; then
    echo "== Creating virtualenv =="
    python3 -m venv venv
fi
source venv/bin/activate
echo "== Installing dependencies (first run may take a few minutes) =="
pip install -q -r requirements.txt

# --- database ---
echo "== Preparing local database =="
python manage.py migrate --noinput
if [ ! -f db_local.sqlite3 ]; then
    echo "== No database found: loading demo restaurant =="
    python manage.py seed_demo
fi

# --- static files ---
python manage.py collectstatic --noinput > /dev/null

echo ""
echo "eManage POS (local edition) is running at http://127.0.0.1:8000"
echo "Demo logins: manager / cashier / tunde  (password: demo1234)"
echo "Press Ctrl+C to stop."
echo ""
exec waitress-serve --listen=0.0.0.0:8000 emanagement.wsgi:application
