@echo off
rem Remove Rockbox from an iPod Classic 6G (see README.txt next to this file). Extra arguments are passed through.
cd /d "%~dp0.."
where python >nul 2>nul
if errorlevel 1 (
    echo Python 3 is not installed or not on PATH.
    pause
    exit /b 1
)
python tools\remove_rockbox.py %*
echo.
pause
