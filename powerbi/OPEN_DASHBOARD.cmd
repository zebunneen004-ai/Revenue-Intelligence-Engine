@echo off
cd /d "%~dp0.."
if exist "build\powerbi\Revenue_Intelligence_Engine.pbip" goto open
where py >nul 2>nul
if errorlevel 1 (python scripts\prepare_powerbi.py) else (py -3 scripts\prepare_powerbi.py)
if errorlevel 1 goto fail
:open
start "" "%CD%\build\powerbi\Revenue_Intelligence_Engine.pbip"
exit /b 0
:fail
echo Setup failed. Check Python 3 is installed and the full ZIP is extracted.
pause
exit /b 1
