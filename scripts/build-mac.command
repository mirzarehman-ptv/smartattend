#!/bin/bash
# Builds SmartAttend.dmg on this Mac. Needs Python 3 and Node.js (nodejs.org) and internet.
set -e
cd "$(dirname "$0")/../backend"
python3 -m pip install --user flask waitress openpyxl reportlab pymssql pyinstaller
python3 -m PyInstaller --noconfirm --onedir --name smartattend-server --add-data "../frontend:frontend" --add-data "../sql:sql" --add-data "fonts:fonts" --hidden-import station_report --hidden-import pymssql --hidden-import waitress --hidden-import seed_demo app.py
cd ../desktop
npm install
CSC_IDENTITY_AUTO_DISCOVERY=false npm run dist:mac
APP=$(ls -d dist/mac*/SmartAttend.app)
xattr -cr "$APP"
find "$APP/Contents/Resources/server" -type f \( -name "*.so" -o -name "*.dylib" -o -perm -u+x \) -exec codesign --force --sign - {} \; 2>/dev/null || true
codesign --force --deep --sign - "$APP"
rm -rf dmgroot && mkdir dmgroot && cp -R "$APP" dmgroot/ && ln -s /Applications dmgroot/Applications
hdiutil create -volname SmartAttend -srcfolder dmgroot -ov -format UDZO dist/SmartAttend.dmg
echo ""; echo "Done. The disk image is in desktop/dist"; open dist
