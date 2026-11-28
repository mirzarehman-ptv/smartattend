@echo off
REM Builds SmartAttend-Setup.exe on this Windows PC. Needs Python 3.10+ and Node.js 18+ and internet.
setlocal
cd /d "%~dp0..\backend"
python -m pip install -r requirements.txt pyinstaller || goto :err
pyinstaller --noconfirm --onedir --name smartattend-server --add-data "..\frontend;frontend" --add-data "..\sql;sql" --add-data "fonts;fonts" --hidden-import station_report --hidden-import pyodbc --hidden-import waitress --hidden-import seed_demo app.py || goto :err
cd /d "%~dp0..\desktop"
call npm install || goto :err
call npm run dist:win || goto :err
echo.
echo Done. The installer is in the folder desktop\dist
start "" "%~dp0..\desktop\dist"
pause
goto :eof
:err
echo Build failed. See the message above.
pause
