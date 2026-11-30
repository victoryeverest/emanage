@echo off
REM Start eManage POS (single-business local edition).
REM - creates a virtualenv on first run and installs dependencies
REM - prepares the local database (demo restaurant ships with the package)
REM - collects static files
REM - serves the app with waitress on http://localhost:8000
REM Stop with Ctrl+C (close the window afterwards).
setlocal
cd /d "%~dp0"
set EMANAGE_MODE=single

if not exist venv (
    echo == Creating virtualenv ==
    py -m venv venv || python -m venv venv || goto :error
)
call venv\Scripts\activate.bat || goto :error

echo == Installing dependencies ^(first run may take a few minutes^) ==
pip install -q -r requirements.txt || goto :error

echo == Preparing local database ==
python manage.py migrate --noinput || goto :error

python manage.py collectstatic --noinput > nul || goto :error

echo.
echo eManage POS ^(local edition^) is running at http://127.0.0.1:8000
echo Demo logins: manager / cashier / tunde  ^(password: demo1234^)
echo Press Ctrl+C to stop.
echo.
waitress-serve --listen=0.0.0.0:8000 emanagement.wsgi:application
goto :eof

:error
echo.
echo ============================================================
echo  SETUP FAILED - see the error above.
echo  Most common causes:
echo   - Python 3.11+ is not installed or not on PATH
echo     ^(get it from https://www.python.org/downloads/^)
echo   - no internet on first run \(packages must download once\)
echo ============================================================
pause
exit /b 1
