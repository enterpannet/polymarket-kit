@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
echo [Polymarket Momentum Bot - PAPER MODE + DASHBOARD]
echo หยุดทั้งหมด = กด Ctrl+C ในหน้าต่างนี้ (dashboard เปิดใน browser)
echo.
.venv\Scripts\python.exe main.py run
pause
