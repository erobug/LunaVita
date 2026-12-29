@echo off
setlocal
cd /d "%~dp0" || exit /b 1
python -B -X utf8 capture.py --ocr dialogue %*
set "rc=%errorlevel%"
if "%~1"=="" pause
exit /b %rc%
