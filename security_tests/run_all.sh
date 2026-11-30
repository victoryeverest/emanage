#!/bin/bash
# Run the full security test suite (multi-tenant edition).
#
# What it does:
#   1. reset the demo database (seed_demo: one restaurant business)
#   2. add the rival-business fixtures (pentest_setup)
#   3. start the server locally
#   4. run all 44 automated attack checks (pentest.py)
#   5. stop the server and print the summary
#
# Usage:  bash security_tests/run_all.sh
set -e
cd "$(dirname "$0")/.."

PORT=8010
BASE="http://127.0.0.1:$PORT"
export EMANAGE_TEST_BASE="$BASE"

echo "== 1/4 Seeding demo business =="
python3 manage.py seed_demo

echo "== 2/4 Creating rival-business fixtures =="
python3 security_tests/pentest_setup.py

echo "== 3/4 Starting server on $BASE =="
python3 manage.py runserver "127.0.0.1:$PORT" --noreload > /tmp/emanage_pentest_server.log 2>&1 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null || true' EXIT
sleep 4

echo "== 4/4 Running 44 attack checks =="
EMANAGE_TEST_BASE="$BASE" python3 security_tests/pentest.py
