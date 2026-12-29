@echo off
setlocal
cd /d "%~dp0" || exit /b 1
if "%~1"=="" (
  python -B -X utf8 translator\probe_qr.py
) else (
  python -B -X utf8 translator\probe_qr.py "%~1"
)
set "rc=%errorlevel%"
pause
exit /b %rc%
