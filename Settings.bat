@echo off
rem Double-click to open the settings window (choose your folders by clicking).
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel%==0 (py -3 organizer.py --setup) else (python organizer.py --setup)
if errorlevel 1 pause
