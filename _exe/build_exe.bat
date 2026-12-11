@echo off
rem =====================================================================
rem  build_exe.bat - wrapper for build_exe.py (Starter Kit _exe)
rem
rem  ASCII only on purpose: a .bat with Cyrillic text turns into garbage in
rem  cmd.exe with the default code page. All Russian messages come from
rem  Python, which switches its own streams to UTF-8.
rem
rem  Usage:
rem    build_exe.bat                    build everything (auto-detection)
rem    build_exe.bat --dry-run          show the plan only
rem    build_exe.bat --only app         app only, without the launcher
rem    build_exe.bat --clean-all        drop build\temp and build\spec first
rem    build_exe.bat --script main.pyw --name MyApp
rem
rem  Any argument is passed to build_exe.py as is.
rem =====================================================================
setlocal EnableExtensions
set "BUILD_SCRIPT=%~dp0build_exe.py"

if not exist "%BUILD_SCRIPT%" (
    echo [ERROR] build_exe.py not found next to this .bat:
    echo         "%BUILD_SCRIPT%"
    pause
    exit /b 1
)

rem Python 3.15 is what the builder requires; it relaunches itself if needed,
rem so the fallbacks below only matter on a machine without the py launcher.
set "PY_CMD="
py -3.15 -c "import sys" >nul 2>&1 && set "PY_CMD=py -3.15"
if not defined PY_CMD py -3 -c "import sys" >nul 2>&1 && set "PY_CMD=py -3"
if not defined PY_CMD python -c "import sys" >nul 2>&1 && set "PY_CMD=python"

if not defined PY_CMD (
    echo [ERROR] Python not found. Install Python 3.15 (with the py launcher)
    echo         and run this file again.
    pause
    exit /b 1
)

%PY_CMD% "%BUILD_SCRIPT%" %*
set "CODE=%ERRORLEVEL%"
endlocal & exit /b %CODE%
