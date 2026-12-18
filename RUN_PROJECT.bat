@echo off
setlocal
cd /d "%~dp0"
title Grade Report System - Automatic Setup

where powershell.exe >nul 2>nul
if errorlevel 1 (
  echo ERROR: Windows PowerShell was not found. It is included with supported Windows versions.
  echo Please run this project on Windows 10 or Windows 11.
  pause
  exit /b 1
)

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_and_run.ps1"
if errorlevel 1 (
  echo.
  echo The project could not start. See the message above.
  pause
  exit /b 1
)
endlocal
