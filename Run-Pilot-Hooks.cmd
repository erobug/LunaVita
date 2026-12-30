@echo off
setlocal
cd /d "%~dp0" || exit /b 1
set "rc=0"
for %%G in (PCSG00648 PCSG00829 PCSG00459) do (
    call Run-Pilot.cmd %%G --hook --builtin --inspect --to third --check-hooks
    if errorlevel 1 set "rc=1"
)
exit /b %rc%
