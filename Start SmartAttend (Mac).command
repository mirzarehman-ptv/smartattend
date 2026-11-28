#!/bin/bash
# SmartAttend for Mac: double-click to start. The first time, right-click it and choose Open.
cd "$(dirname "$0")/backend" || exit 1
if ! command -v python3 >/dev/null 2>&1 || ! python3 -c "import sys" >/dev/null 2>&1; then
  echo ""
  echo "  Python is not installed. Python install nahi hai."
  echo "  Download page khul raha hai: Python 3.13 (macOS installer) install karein, phir yeh file dobara kholein."
  open "https://www.python.org/downloads/macos/"
  read -n 1 -s -r -p "  Press any key to close"
  exit 1
fi
if [ ! -f data/installed.txt ]; then
  echo ""
  echo "  SmartAttend pehli dafa chal raha hai. Zaroori hisse download ho rahe hain (1-2 minute, internet chahiye)."
  python3 -m pip install --user --disable-pip-version-check flask waitress openpyxl reportlab || { echo "  Download nahi ho saka. Internet check karein."; read -n 1 -s -r; exit 1; }
  python3 -m pip install --user --disable-pip-version-check pyodbc >/dev/null 2>&1 || true
  mkdir -p data && echo installed > data/installed.txt
fi
echo ""
echo "  SmartAttend chal raha hai. Browser khud khul jayega. Yeh window band karne se SmartAttend band ho jayega."
echo ""
export SMARTATTEND_OPEN_BROWSER=1
python3 app.py
