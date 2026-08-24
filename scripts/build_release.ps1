$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $PSScriptRoot
$dist = Join-Path $root "dist"
$kit = Join-Path $dist "polymarket-test-kit"

if (Test-Path $kit) { Remove-Item -Recurse -Force $kit }
New-Item -ItemType Directory -Force $kit | Out-Null

Write-Host "== copying bot =="
New-Item -ItemType Directory -Force (Join-Path $kit "bot") | Out-Null
robocopy (Join-Path $root "src") (Join-Path $kit "bot\src") /E /XD __pycache__ /NFL /NDL /NJH | Out-Null
robocopy (Join-Path $root "dashboard") (Join-Path $kit "bot\dashboard") /E /NFL /NDL /NJH | Out-Null
foreach ($f in @("main.py", "config.json", "requirements.txt", "README.md", ".env.example")) {
    Copy-Item (Join-Path $root $f) (Join-Path $kit "bot\$f") -Force
}
New-Item -ItemType Directory -Force (Join-Path $kit "bot\scripts") | Out-Null
Copy-Item (Join-Path $root "scripts\smoke_api.py") (Join-Path $kit "bot\scripts\") -Force
if (Test-Path (Join-Path $root ".env")) {
    Copy-Item (Join-Path $root ".env") (Join-Path $kit "bot\.env") -Force
    Write-Host "   (.env copied - contains secrets, keep the zip private)"
}

Write-Host "== copying poly_data =="
$pd = "D:\Tong\2026\poly_data"
$havePd = Test-Path (Join-Path $pd "update.py")
if ($havePd) {
    New-Item -ItemType Directory -Force (Join-Path $kit "poly_data") | Out-Null
    foreach ($d in @("update_utils", "poly_utils")) {
        robocopy (Join-Path $pd $d) (Join-Path $kit "poly_data\$d") /E /XD __pycache__ /NFL /NDL /NJH | Out-Null
    }
    foreach ($f in @("update.py", "pyproject.toml", "uv.lock", "README.md")) {
        Copy-Item (Join-Path $pd $f) (Join-Path $kit "poly_data\$f") -Force
    }
    if (Test-Path (Join-Path $pd ".env")) {
        Copy-Item (Join-Path $pd ".env") (Join-Path $kit "poly_data\.env") -Force
    }
} else {
    Write-Host "   poly_data not found at $pd - skipped"
}

Write-Host "== generating launcher scripts =="

$installCmd = @'
@echo off
setlocal
echo [1/3] checking Python...
python --version >nul 2>nul || (
  echo Python 3.10+ is REQUIRED. Install from https://www.python.org/downloads/
  echo IMPORTANT: tick "Add python.exe to PATH" during install.
  pause
  exit /b 1
)
python --version

echo [2/3] installing bot dependencies...
pushd "%~dp0bot"
python -m venv .venv
.\.venv\Scripts\python -m pip install --quiet --disable-pip-version-check -r requirements.txt
popd

echo [3/3] installing poly_data (backfill tool)...
where uv >nul 2>nul
if errorlevel 1 (
  echo installing uv...
  powershell -NoProfile -c "irm https://astral.sh/uv/install.ps1 | iex"
)
pushd "%~dp0poly_data"
uv sync
popd

echo.
echo INSTALL COMPLETE.
echo Next: double-click START-BOT.cmd  ^(close and reopen terminals if uv was just installed^)
pause
'@

$startBotCmd = @'
@echo off
cd /d "%~dp0bot"
set PYTHONUTF8=1
title Polymarket Bot (paper 100 USD)
echo [Polymarket Momentum Bot - PAPER MODE + DASHBOARD]
echo Stop everything = close this window or press Ctrl+C twice
echo Emergency flatten = put an empty file named STOP into the bot folder
echo.
:start
.venv\Scripts\python.exe main.py run
if exist STOP (
  echo.
  echo STOP file detected - staying down. Delete STOP to allow restart.
  pause
  goto :eof
)
echo.
echo [%time%] bot exited - auto-restart in 15s ^(delete nothing, close window to cancel^)
timeout /t 15 >nul
goto start
'@

$startBackfillCmd = @'
@echo off
cd /d "%~dp0poly_data"
title PolyData Backfill (resumable)
echo [PolyData backfill] safe to close anytime - it resumes automatically.
:start
uv run poly-data
echo.
echo [%time%] pipeline exited - restarting in 30s ^(close window to cancel^)
timeout /t 30 >nul
goto start
'@

$statusCmd = @'
@echo off
cd /d "%~dp0bot"
set PYTHONUTF8=1
.venv\Scripts\python.exe main.py status
echo.
pause
'@

Set-Content (Join-Path $kit "INSTALL.cmd") $installCmd -Encoding ASCII
Set-Content (Join-Path $kit "START-BOT.cmd") $startBotCmd -Encoding ASCII
Set-Content (Join-Path $kit "START-BACKFILL.cmd") $startBackfillCmd -Encoding ASCII
Set-Content (Join-Path $kit "STATUS.cmd") $statusCmd -Encoding ASCII

$readme = @"
POLYMARKET TEST KIT - 1 MONTH PAPER RUN
========================================

WHAT IS INSIDE
  bot\        momentum trading bot (paper money 100 USD) + live web dashboard
  poly_data\  historical trade downloader (research/backtest data)

FIRST TIME ON THIS MACHINE (internet required)
  1. Install Python 3.10+  (tick 'Add python.exe to PATH')
  2. Double-click INSTALL.cmd   (one time only)

DAILY USE
  START-BOT.cmd       -> bot + dashboard (browser opens by itself)
                         auto-restarts if it crashes
  STATUS.cmd          -> cash / open positions summary
  START-BACKFILL.cmd  -> optional, downloads history for later analysis

EMERGENCY STOP (sell all + halt)
  Put an empty file named STOP into the  bot\  folder.
  The bot sells everything within ~30s and stays down.
  Delete the STOP file to allow starting again.

RESET PAPER MONEY (fresh 100 USD)
  Open terminal in bot\ then:
    .venv\Scripts\python main.py reset
  then start again.

NOTES
  - poly_data\.env contains a HyperSync API token. KEEP THE ZIP PRIVATE.
  - First backfill on free tier can take hours-days. It resumes on rerun.
  - Paper results are NOT guaranteed profits. Losses can reach the daily cap.
"@
Set-Content (Join-Path $kit "READ-ME-FIRST.txt") $readme -Encoding UTF8

Write-Host "== zipping =="
$zip = Join-Path $dist "polymarket-test-kit.zip"
if (Test-Path $zip) { Remove-Item $zip -Force }
Compress-Archive -Path $kit -DestinationPath $zip -Force

$mb = [Math]::Round((Get-Item $zip).Length / 1MB, 2)
Write-Host ""
Write-Host "DONE: $zip ($mb MB)"
Get-ChildItem $kit | Select-Object Name | Format-Wide -Column 4
