@echo off
REM Central server mode: one PC runs SmartAttend, all stations open http://THIS-PC-IP:8765
cd /d "%~dp0..\backend"
python -m pip install -r requirements.txt
set SMARTATTEND_HOST=0.0.0.0
python app.py
