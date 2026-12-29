@echo off
setlocal
cd /d "%~dp0" || exit /b 1
python -B -X utf8 qr_subtitles.py PCSG00619 %*
set "rc=%errorlevel%"
if not "%rc%"=="0" if "%~1"=="" pause
exit /b %rc%
