@echo off
setlocal DisableDelayedExpansion
set "panel=%~dp0skills\better-personal-rag\scripts\launcher.py"
if defined BPR_OPEN_SEARCH set "panel=%~dp0skills\better-personal-rag\scripts\desktop.py"
if defined BPR_OPEN_NOTES set "panel=%~dp0skills\better-personal-rag\scripts\workbench.py"
set "probe=import sys, tkinter; sys.exit(sys.version_info < (3, 11))"
cd /d "%SystemRoot%"
if not exist "%panel%" goto missing
"%SystemRoot%\System32\where.exe" pythonw.exe >nul 2>nul
if not errorlevel 1 python.exe -I -B -c "%probe%" >nul 2>nul
if not errorlevel 1 (
    start "" pythonw.exe -I -B -X utf8 "%panel%"
    exit /b 0
)
"%SystemRoot%\System32\where.exe" pyw.exe >nul 2>nul
if not errorlevel 1 py.exe -3 -I -B -c "%probe%" >nul 2>nul
if not errorlevel 1 (
    start "" pyw.exe -3 -I -B -X utf8 "%panel%"
    exit /b 0
)
echo Install Python 3.11 or newer with Tk, then try again.
pause
exit /b 1
:missing
echo Missing launcher. Keep all CMD files next to the skills folder.
pause
exit /b 1
