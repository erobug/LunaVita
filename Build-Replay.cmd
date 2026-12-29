@echo off
setlocal
cd /d "%~dp0" || exit /b 1
python -B -X utf8 prepare_emulator.py || exit /b 1
cd build || exit /b 1
cl /nologo /O2 /c /TC Vita3K\external\miniz\miniz.c /Fominiz.obj || exit /b 1
cl /nologo /O2 /std:c++20 /EHsc /utf-8 /IVita3K\external\miniz Vita3K\vita3k\io\tests\qr_replay.cpp miniz.obj /Feqr_replay.exe || exit /b 1
