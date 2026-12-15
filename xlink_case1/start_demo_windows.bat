@echo off
REM ======================================================================
REM  XLINK-1427 demo - Windows launcher (no admin rights needed)
REM  Usage: double-click this file, or from cmd:
REM         start_demo_windows.bat  [path-to-oss-cad-suite-folder]
REM  Default OSS CAD Suite location: %USERPROFILE%\eda\oss-cad-suite
REM ======================================================================
set "OSS=%USERPROFILE%\eda\oss-cad-suite"
if not "%~1"=="" set "OSS=%~1"
if not exist "%OSS%\environment.bat" (
  echo [ERROR] OSS CAD Suite not found at "%OSS%"
  echo         Extract it there, or run:  start_demo_windows.bat C:\path\to\oss-cad-suite
  pause
  exit /b 1
)
call "%OSS%\environment.bat"
cd /d "%~dp0"

REM Pick a Python: python.org install (py launcher) first, else the one inside OSS CAD Suite
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY (where python >nul 2>nul && set "PY=python")
if not defined PY (where python3 >nul 2>nul && set "PY=python3")
if not defined PY (
  echo [ERROR] No Python found. Install Python from python.org ^(no admin needed^) and re-run.
  pause
  exit /b 1
)
echo Using Python: %PY%
%PY% -m pip install --user -q -r requirements.txt
%PY% agent.py --check
doskey python=%PY% $*
echo.
echo ======================================================================
echo  Ready. Commands:
echo    python agent.py --offline                       (no API key needed)
echo    set ANTHROPIC_API_KEY=sk-ant-...                 (once per window)
echo    python agent.py --seed seeds\rushed_attempt.v   (live demo)
echo    start work                                      (open results folder)
echo ======================================================================
cmd /k
