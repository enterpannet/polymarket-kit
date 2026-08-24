@echo off
cd /d "%~dp0"
echo [Polymarket Momentum Bot - PAPER MODE]
echo หยุดบอท = กด Ctrl+C ในหน้าต่างนี้
echo.
.venv\Scripts\python.exe main.py run
pause
