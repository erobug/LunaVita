@echo off
setlocal
cd /d "%~dp0" || exit /b 1
python -B -X utf8 launch_qr.py PCSG00619 --auto --engine Flamecho %*
set "rc=%errorlevel%"
if not "%rc%"=="0" if "%~1"=="" pause
exit /b %rc%
