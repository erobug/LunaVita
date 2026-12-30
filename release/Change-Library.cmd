@echo off
setlocal
cd /d "%~dp0app" || goto failed
"python\python.exe" -B -X utf8 portable_start.py setup
if not errorlevel 1 exit /b 0
:failed
echo Please check README.txt and extract the entire ZIP.
pause
exit /b 1
