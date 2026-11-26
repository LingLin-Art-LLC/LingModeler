@echo off
rem LingModeler launcher (Windows): uses the bundled exe when present, else ling from ..\ling (release, then debug), else ling on PATH.
rem Output goes to lingmodeler.log; if the program stops with an error the last lines are shown here.
setlocal
set ROOT=%~dp0
cd /d "%ROOT%"
if exist "%ROOT%LingModeler.exe" (
  start "" "%ROOT%LingModeler.exe" %*
  exit /b 0
)
set LING=%ROOT%..\ling\target\release\ling.exe
if not exist "%LING%" set LING=%ROOT%..\ling\target\debug\ling.exe
if not exist "%LING%" (
  where ling >nul 2>nul
  if errorlevel 1 (
    echo Could not find ling. Build it:  cd ..\ling ^&^& cargo build --release --bin ling
    echo or install it:  irm https://ling-lang.org/install.ps1 ^| iex
    pause
    exit /b 1
  )
  set LING=ling
)
set RUST_BACKTRACE=1
"%LING%" run --interp ling\main.ling %* > "%ROOT%lingmodeler.log" 2>&1
if errorlevel 1 (
  echo LingModeler stopped with an error ^(exit code %errorlevel%^). Last lines of lingmodeler.log:
  powershell -NoProfile -Command "Get-Content -Tail 40 '%ROOT%lingmodeler.log'"
  pause
)
