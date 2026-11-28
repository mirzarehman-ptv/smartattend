@echo off
title SmartAttend
color 0E
cd /d "%~dp0backend"

rem ---- find Python -------------------------------------------------------
set "PY="
py -3 -c "import sys" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys" >nul 2>&1 && set "PY=python"
if not defined PY goto :nopython

rem ---- first start: install the parts SmartAttend needs ---------------------
if exist "data\installed.txt" goto :run
echo.
echo   SmartAttend pehli dafa chal raha hai.
echo   Zaroori hisse download ho rahe hain. 1 se 2 minute lagenge, internet chahiye.
echo   First start: downloading the parts SmartAttend needs. This takes 1-2 minutes.
echo.
%PY% -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto :pipfailed
if not exist data mkdir data
echo installed> "data\installed.txt"

rem desktop shortcut with the PTV icon
powershell -NoProfile -ExecutionPolicy Bypass -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\SmartAttend.lnk'); $s.TargetPath='%~dp0Start SmartAttend.bat'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%~dp0frontend\assets\smartattend.ico'; $s.Save()" >nul 2>&1
echo   Desktop par SmartAttend ka icon ban gaya hai. Agli dafa wahan se kholein.
echo.

:run
echo.
echo   SmartAttend chal raha hai. Browser khud khul jayega.
echo   Jab tak SmartAttend istemal karein, yeh kali window band na karein.
echo   SmartAttend band karna ho to yeh window band kar dein.
echo.
echo   SmartAttend is running. Keep this window open. Close it to stop SmartAttend.
echo   Address: http://127.0.0.1:8765
echo.
set SMARTATTEND_OPEN_BROWSER=1
%PY% app.py
echo.
echo   SmartAttend ruk gaya hai. SmartAttend has stopped.
pause
exit /b 0

:nopython
echo.
echo   Is computer par Python install nahi hai. Python is not installed on this PC.
echo.
echo   1. Abhi Python ka download page khulega. Wahan se Python 3.13 download karein.
echo   2. Install ki pehli screen par neeche "Add python.exe to PATH" par tick lagayein,
echo      phir "Install Now" dabayein.
echo   3. Install mukammal ho jaye to "Start SmartAttend" par dobara double-click karein.
echo.
start "" "https://www.python.org/downloads/windows/"
pause
exit /b 1

:pipfailed
echo.
echo   Zaroori hisse download nahi ho sake. Could not download the required parts.
echo   Internet connection check karein aur "Start SmartAttend" dobara chalayein.
echo   Agar office mein internet band hai to IT se kahein ke yeh files ijazat dein:
echo   pypi.org aur files.pythonhosted.org
echo.
pause
exit /b 1
