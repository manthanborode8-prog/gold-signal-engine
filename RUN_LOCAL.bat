@echo off
setlocal
cd /d "%~dp0"

echo === Gold (XAUUSD) Strict MT5 Signal Engine - Local Launcher ===
where python >nul 2>nul
if errorlevel 1 (
  echo Python was not found in PATH. Install Python 3.10+ first.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo Creating virtual environment in .venv ...
  python -m venv .venv
  if errorlevel 1 (
    pause
    exit /b 1
  )
  echo Installing dependencies + MetaTrader5 ...
  ".venv\Scripts\python.exe" -m pip install --upgrade pip
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  ".venv\Scripts\python.exe" -m pip install MetaTrader5
  ".venv\Scripts\python.exe" -m pip install --no-deps -e .
)

echo.
echo IMPORTANT: Open your broker's MetaTrader 5 terminal and log in (demo account is fine) BEFORE running.
echo.
set /p MT5_SYM="Enter exact MT5 Gold symbol (leave blank to auto-detect XAUUSD/XAUUSDm/GOLD): "
set /p UTC_OFF="Enter broker server UTC offset hours (e.g. 2 or 3, leave blank for auto-detect): "

set "EXTRA_ARGS="
if not "%MT5_SYM%"=="" set "EXTRA_ARGS=%EXTRA_ARGS% --mt5-symbol %MT5_SYM%"
if not "%UTC_OFF%"=="" set "EXTRA_ARGS=%EXTRA_ARGS% --server-utc-offset %UTC_OFF%"

echo Running strict MT5 engine (trend_precision + partial_1r) on CLOSED H4 candles ...
".venv\Scripts\python.exe" -m gold_engine.cli run --symbol XAUUSD --timeframe H4 --bars 5000 --preset trend_precision --exit-mode partial_1r --source mt5 %EXTRA_ARGS% --with-backtest --write-reports --build-docs
if errorlevel 1 (
  echo.
  echo ERROR: MT5 run failed. Refusing to fall back silently to Yahoo futures.
  echo Check that MetaTrader 5 is running, logged in, and the symbol is enabled in Market Watch.
  pause
  exit /b 1
)

echo Starting local live MT5 dashboard at http://127.0.0.1:8787/ ...
start "" "http://127.0.0.1:8787/"
".venv\Scripts\python.exe" -m gold_engine.cli serve --docs-dir docs --host 127.0.0.1 --port 8787 %EXTRA_ARGS%
pause
