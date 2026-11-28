@echo off
REM Runs SmartAttend in your browser without building anything.
cd /d "%~dp0..\backend"
python -m pip install -r requirements.txt || goto :err
start "" http://127.0.0.1:8765
python app.py
goto :eof
:err
echo Python 3.10 or newer is needed. Install it from python.org and tick "Add python.exe to PATH".
pause
