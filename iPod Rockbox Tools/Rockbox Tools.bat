@echo off
setlocal EnableExtensions
rem Windows tools by full path: a Git/Cygwin find or sort earlier in PATH would break this script.
set "S=%SystemRoot%\System32"
rem iPod Rockbox Tools for Windows: install the Rockbox bootloader (Rockbox or Apple first) or remove it,
rem on an iPod Classic 6G. Runs from the iPod itself or from a PC folder. See README.txt.
if /i "%~1"=="--from-temp" goto main

rem The iPod's drive disappears in DFU mode, and cmd reads a running .bat from disk as it goes. So copy
rem the tools to TEMP and carry on from that copy: starting it without CALL never comes back here.
set "T=%TEMP%\ipod-rockbox-tools"
if /i "%~dp0"=="%T%\" goto main
if not exist "%T%\" mkdir "%T%"
"%S%\xcopy.exe" "%~dp0*" "%T%\" /e /i /y /q >nul
if errorlevel 1 goto copyfailed
cd /d "%T%"
"%T%\Rockbox Tools.bat" --from-temp "%~d0"

:copyfailed
echo Could not copy the tools to "%T%".
pause
exit /b 1

:main
cd /d "%~dp0"
set "MK=%~dp0bin\mks5lboot.exe"
set "LOG=%~dp0last-run.log"
rem Run log. The iPod's drive is gone after DFU, so each run writes to PENDING on this PC and
rem PENDING is added to the iPod's logs\pc.log at the start of the next run from the iPod.
set "PENDING=%TEMP%\ipod-rockbox-tools-pending.log"
>>"%PENDING%" echo %DATE% %TIME% start on %COMPUTERNAME% (Windows), from %~2
set "IPOD="
if not "%~2"=="" if exist "%~2\iPod_Control\" set "IPOD=%~2"
echo.
echo  iPod Rockbox Tools (iPod Classic 6G)
echo  ====================================
if defined IPOD echo  Started from the iPod (%IPOD%).
if not defined IPOD echo  Started from this PC.
echo.
echo  1 = Install Rockbox. Rockbox starts by default; hold MENU at power-on, or set hold, for Apple.
echo  2 = Install Rockbox. Apple starts by default; hold MENU at power-on, or set hold, for Rockbox.
echo  3 = Remove Rockbox. The iPod always starts the Apple firmware.
echo  Q = Quit, nothing changed.
echo.
"%S%\choice.exe" /c 123Q /n /m "Choose 1, 2, 3 or Q: "
if errorlevel 4 exit /b 0
if errorlevel 3 goto pick_remove
if errorlevel 2 goto pick_apple
set "MODE=rockbox"
set "BL=%~dp0bootloaders\rockbox-first.ipod"
goto check_rockbox
:pick_apple
set "MODE=apple"
set "BL=%~dp0bootloaders\apple-first.ipod"
goto check_rockbox
:pick_remove
set "MODE=remove"
goto dfu

:check_rockbox
if not defined IPOD goto norbcheck
if exist "%IPOD%\.rockbox\rockbox.ipod" goto dfu
echo.
echo  Rockbox's files (.rockbox) are not on this iPod. Without them the bootloader shows
echo  "Can't load rockbox.ipod" when Rockbox is chosen. Copy Rockbox 4.0 onto the iPod first
echo  (unzip rockbox-ipod6g-4.0.zip onto the iPod's drive), or carry on anyway.
"%S%\choice.exe" /c YN /n /m "Carry on anyway? Y/N: "
if errorlevel 2 exit /b 0
goto dfu
:norbcheck
echo.
echo  Make sure Rockbox 4.0 (the .rockbox folder) is on the iPod's drive.

:dfu
>>"%PENDING%" echo %DATE% %TIME% chose %MODE%
if not defined IPOD goto itunes
if not exist "%IPOD%\iPod Rockbox Tools\logs\" mkdir "%IPOD%\iPod Rockbox Tools\logs" 2>nul
type "%PENDING%" >>"%IPOD%\iPod Rockbox Tools\logs\pc.log" 2>nul
if not errorlevel 1 type nul >"%PENDING%"
echo.
echo  Ejecting the iPod drive %IPOD% ...
"%S%\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -Command "(New-Object -ComObject Shell.Application).Namespace(17).ParseName('%IPOD%\').InvokeVerb('Eject')" >nul 2>nul
"%S%\PING.EXE" -n 4 127.0.0.1 >nul
:itunes
"%S%\tasklist.exe" /fi "imagename eq iTunes.exe" 2>nul | "%S%\find.exe" /i "iTunes.exe" >nul
if not errorlevel 1 echo  WARNING: iTunes is running. Close it, or the DFU step may fail.
"%S%\tasklist.exe" /fi "imagename eq iTunesHelper.exe" 2>nul | "%S%\find.exe" /i "iTunesHelper.exe" >nul
if not errorlevel 1 echo  WARNING: iTunesHelper is running. End it in Task Manager, or the DFU step may fail.
echo.
echo  NOW, ON THE iPOD:
echo   1. If Windows still shows the iPod as a drive, eject it (Safely Remove). Keep the cable in.
echo   2. Hold SELECT + MENU about 12 seconds, until the screen stays black (DFU mode).
echo  DFU mode is in the iPod's chip: a failed attempt leaves the iPod unchanged.
echo.
echo  Waiting for DFU (up to 5 minutes) ...
set /a N=0
:waitdfu
"%MK%" --dfuscan 2>&1 | "%S%\find.exe" "DFU device state" >nul
if not errorlevel 1 goto send
set /a N+=1
if %N% geq 150 goto nodfu
"%S%\PING.EXE" -n 3 127.0.0.1 >nul
goto waitdfu

:send
echo  DFU found. Sending ...
if "%MODE%"=="remove" goto send_remove
"%MK%" --bl-inst "%BL%" >"%LOG%" 2>&1
set "RC=%ERRORLEVEL%"
goto sent
:send_remove
"%MK%" --bl-uninst ipod6g >"%LOG%" 2>&1
set "RC=%ERRORLEVEL%"
:sent
if not "%RC%"=="0" goto failed
"%S%\find.exe" "sent successfully" "%LOG%" >nul
if errorlevel 1 goto failed
>>"%PENDING%" echo %DATE% %TIME% %MODE%: sent OK
>>"%PENDING%" type "%LOG%"
echo.
echo  Sent. LISTEN: a double beep = done (then the iPod restarts by itself).
echo  A single low tone = refused, nothing changed.
echo.
if "%MODE%"=="rockbox" echo  The iPod now starts Rockbox. Hold MENU at power-on, or set hold, for the Apple firmware.
if "%MODE%"=="apple" echo  The iPod now starts the Apple firmware. Hold MENU at power-on, or set hold, for Rockbox.
if "%MODE%"=="apple" echo  To try it: hold MENU + SELECT until the screen goes off, let go, then hold MENU alone.
if "%MODE%"=="remove" echo  Rockbox's bootloader is gone; the iPod starts the Apple firmware every time.
if "%MODE%"=="remove" echo  Rockbox's files (.rockbox) are still on the iPod and harmless; delete them if you like.
echo  Do NOT update the Apple firmware to 2.0.4 in iTunes.
goto end

:nodfu
>>"%PENDING%" echo %DATE% %TIME% %MODE%: no DFU device within 5 minutes, nothing sent
echo.
echo  No iPod in DFU mode within 5 minutes. Nothing changed. Run this again to retry.
echo  (iTunes must be installed: its driver is what talks to DFU mode.)
goto end

:failed
>>"%PENDING%" echo %DATE% %TIME% %MODE%: FAILED (exit %RC%)
>>"%PENDING%" type "%LOG%"
echo.
echo  FAILED, nothing changed. mks5lboot said:
type "%LOG%"

:end
echo.
pause
