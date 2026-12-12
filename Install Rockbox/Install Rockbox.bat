@echo off
rem Install Rockbox on an iPod Classic 6G (see README.txt next to this file). Extra arguments are passed through,
rem e.g.  "Install Rockbox.bat" --default apple
cd /d "%~dp0.."
where python >nul 2>nul
if errorlevel 1 (
    echo Python 3 is not installed or not on PATH.
    pause
    exit /b 1
)
python tools\install_rockbox.py %*
echo.
pause
