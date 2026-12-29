@echo off
REM Start de manager. Dubbelklik op dit bestand.
cd /d "%~dp0"

REM Zoek python of py
where python >nul 2>nul
if %errorlevel%==0 (
    python manager.py
    goto :einde
)

where py >nul 2>nul
if %errorlevel%==0 (
    py manager.py
    goto :einde
)

echo.
echo Python is niet gevonden.
echo Installeer Python via https://www.python.org/downloads/
echo en vink tijdens de installatie "Add Python to PATH" aan.
echo.
pause

:einde
pause