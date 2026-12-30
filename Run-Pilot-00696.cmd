@echo off
setlocal
cd /d "%~dp0" || exit /b 1
call Run-Pilot.cmd PCSG00696 --hook --to story --check-dialogue --db local\universal\PCSG00696\hook-test.sqlite
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
exit /b %rc%
