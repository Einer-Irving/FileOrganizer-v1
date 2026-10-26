@echo off
rem Double-click to try the organizer on FAKE files. Your real folders are never touched.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -3 organizer.py --sandbox %*) else (python organizer.py --sandbox %*)
echo.
pause
