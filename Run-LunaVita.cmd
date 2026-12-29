@echo off
setlocal
cd /d "%~dp0" || exit /b 1
start "" pythonw.exe -B -X utf8 "%~dp0font_panel.py"
