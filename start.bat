@echo off
rem Opens the live dashboard. Double-click to run, and keep the window open. setup.bat uses this too.
cd /d "%~dp0"
set "PY="
if exist "%USERPROFILE%\anaconda3\python.exe" set "PY=%USERPROFILE%\anaconda3\python.exe"
if not defined PY for /f "delims=" %%P in ('py -3 -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%P"
if not defined PY for /f "delims=" %%P in ('python -c "import sys;print(sys.executable)" 2^>nul') do set "PY=%%P"
if not defined PY (
  echo Python 3 was not found. Install it from python.org, then run this again.
) else (
  "%PY%" agent_monitor.py %*
)
pause
