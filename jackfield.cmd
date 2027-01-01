@echo off
rem Starts the control center on Windows and opens the dashboard.
setlocal
cd /d "%~dp0center"
set "PYTHON=py -3"
%PYTHON% -c "" >nul 2>nul
if errorlevel 1 set "PYTHON=python"
%PYTHON% -c "import sys; sys.exit(sys.version_info < (3, 9))" >nul 2>nul
if errorlevel 1 goto nopython
%PYTHON% -m jackfield %*
if errorlevel 1 pause
exit /b

:nopython
echo Jackfield needs Python 3.9 or later. Get it from https://www.python.org/downloads/ and start this again.
pause
exit /b 1
