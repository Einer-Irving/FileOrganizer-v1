@echo off
rem Double-click to organize your Downloads folder. You'll see a preview and be asked before anything moves.
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -3 organizer.py %*) else (python organizer.py %*)
if errorlevel 9009 echo Python was not found. Install it from https://www.python.org/downloads/ and tick "Add Python to PATH".
echo.
pause
