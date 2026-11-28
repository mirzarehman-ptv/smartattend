#!/bin/bash
# Builds SmartAttend.dmg on this Mac. Needs Python 3 and Node.js (nodejs.org) and internet.
set -e
cd "$(dirname "$0")/../backend"
python3 -m pip install --user flask waitress openpyxl reportlab pymssql pyinstaller
python3 -m PyInstaller --noconfirm --onedir --name smartattend-server --add-data "../frontend:frontend" --add-data "../sql:sql" --hidden-import pymssql --hidden-import waitress --hidden-import seed_demo app.py
cd ../desktop
npm install
CSC_IDENTITY_AUTO_DISCOVERY=false npm run dist:mac
echo ""
echo "Done. The disk image is in desktop/dist"
open dist
