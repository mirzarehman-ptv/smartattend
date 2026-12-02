# SmartAttend

AI-enabled attendance software for the ZKTeco biometric devices at all stations.
It reads the existing SQL Server `Biometric` database, the same one the old
AttendanceReport.exe uses, so no data has to be moved. The old and new software
can run side by side during the switch-over.

## What it does

| Area | What you get |
|---|---|
| Overview | Attendance for the day, the PTV network map (stations grouped by city, Islamabad as HQ), station ranking, 30-day trend, late arrivals, recent punches, approvals waiting |
| Search (top bar) | Type a name or personal number on any page: matching staff appear with their attendance on the chosen date |
| Leave deduction (SOP) | Month-end calculation from the biometric SOPs (Circular 05.05.2017, Office Orders HPP/271/190 of 08.01.2019 and HPP/271/2171 of 26.04.2019, Circular 30.09.2024): late + early minutes, less hours worked beyond timings, 7 h = 1 earned leave (6 h for shift staff), 2 free short leaves a month, each further one = 1 day, single-punch days = absence. Rules editable under Settings → Biometric SOP. Excel and PDF |
| iPhone | Settings → iPhone and phones lets phones on the office Wi-Fi open SmartAttend from the PC running it (`http://<PC address>:8765`). In Safari, Share → Add to Home Screen gives a full-screen app with the PTV icon. Same logins and station limits; 5 wrong passwords lock that phone out for 5 minutes |
| Station report | The HR biometric sheet for one station over one or more months, in the Karachi Center layout: a table per department with days attended per month (working days in brackets), check-out not marked, attendance not marked, on leave and remarks, coloured by the same colour code. Remarks and colours are generated from thresholds (`station_report` in config) and can be changed per row; contractual and PBE staff are marked once. Excel and PDF (A4 landscape, Roboto) |
| Attendance search | One day or a date range; name/PNo; station, department, shift; **late by at least 15 min / 30 min / 1 hour / 2 hours (or any minutes) measured from each person's own shift start**, so every shift is covered in one list; **left early by at least N minutes** before own shift end; "came in after" any clock time you choose (with 09:00, 09:15, 09:30, 10:00 shortcuts); "left before"; attendance not marked, late, leave, no punch-out. Excel and PDF of exactly what is on screen |
| Monthly | Everyone's month with a day-by-day strip, sorting and paging. Excel and PDF, plus an **overtime-for-payroll** export |
| Employees | Profile with calendar, leave balance, habits and amendments. Add, edit and transfer employees |
| Amendments | Leave, missing punches, mark absent/overtime, ignore duty, half day, official duty. Attach the signed form. Make directly (with the approving department head's name) or send for approval |
| Planning | Leave balances (casual leave limit of 21), shifts and monthly rosters, gazetted holidays by station, devices |
| Users and roles | Users shared with the old software, which departments each department head approves for, and permissions per role |
| Audit log | Every change: who, when and what. The SmartAttend login cannot edit or delete it |
| Notifications | Approval requests, decisions and transfers, using the old software's Notifications table |
| AI | Needs-attention checks (silent devices, absence spikes, proxy punching, unknown IDs, device clocks, two stations in a day...) and questions in English or Roman Urdu |

### Working side by side with the old software
SmartAttend writes in the same tables and format that AttendanceReport.exe uses
(taken from its own SQL): leave and day codes go to `ShiftOverwrite` with the
code from `Leaves`, missing punches to `CheckInOut` with CheckType 10, rosters to
`UserShifts` / `DepartmentShifts`, holidays to `GazettedLeaves`, users to `Users`
and `UserDepartments`. So an entry made in either program shows in both.
Approval requests, attachments, the audit log, permissions and SmartAttend
passwords live in SmartAttend's own `SA_` tables, which the old software ignores.

### Overtime rule
Overtime = time worked beyond that day's shift length (all worked time on a weekly
off or holiday), counted from 30 minutes by default. Double-pay holiday hours count
twice in the payable column. Change both in Settings.

## Try it now (demo data)

Double-click **Start SmartAttend.bat**. Step-by-step help in Roman Urdu is in *PEHLE YEH PARHEIN.txt*.
It needs Python 3.10 or newer (3.13 recommended). If Python is missing, the download page opens automatically.
On the first start it downloads the required parts and puts a SmartAttend icon on the desktop.

It opens http://127.0.0.1:8765. Sign in with **admin / admin123**, or with **lahore / lahore123** to see the Lahore-only view.
The demo database is generated automatically: the 13 PTV stations, about 410 staff and 75 days of punches.

## Connect the live Biometric database

The attendance data from all stations is in one SQL Server at **192.168.27.31**
(database `Biometric`), the same server the old AttendanceReport software uses.
SmartAttend must run on a PC that can reach that address.

1. On the SQL Server run, in order: `sql/readonly-login.sql` (change the password in it first),
   `sql/smartattend-tables.sql`, and `sql/write-access.sql`. Settings also has a button that
   tries to create the SmartAttend tables itself.
2. In SmartAttend open **Settings** (user menu, top right), choose **SQL Server (Biometric)** and enter the login.
   Leave **ODBC driver** on *Automatic*.
3. Press **Test connection**, then **Check database structure**. If anything is marked
   as not found, press **Download structure report** and send the file (names only, no staff data).
4. Check the **Day codes** list: what each entry of the `Leaves` table means. Correct any guess that is wrong.
5. Tick **Allow SmartAttend to write to the database**, then **Save settings**.
   Until this is ticked SmartAttend only reads.

Sign-in uses the existing `Users` table. Existing passwords still work. A password
changed in SmartAttend is stored hashed in `SA_Passwords` and doesn't affect the old software.

### If table or column names differ

Names come from the old software's own SQL, so they should match. If the live
database differs, edit only the `SCHEMA` dictionary at the top of `backend/db.py`.
Stations are the top-level departments (`Departments.ParentID = 0`); the `Centers`
table is matched to them by name.

## Two ways to deploy

**A. Central server (recommended for 13 stations).** One PC or server near the SQL
Server runs `scripts\run-server.bat`. Every station opens `http://SERVER-IP:8765`
in a browser, or uses the desktop app pointed at that address. There is only one
place to update.

**B. Desktop app on each PC.** One-click installers, with nothing else to install:

* **Easiest: let GitHub build them.** Put this folder in a GitHub repository. The workflow in
  `.github/workflows/build.yml` builds `SmartAttend-Setup-1.0.0.exe` (Windows) and
  `SmartAttend-1.0.0-arm64.dmg` (Apple silicon, M1 to M5; Intel Macs are no longer built) on GitHub's machines. Find them
  under the run's *Artifacts*. Push a tag such as `v1.0.0` to publish them on the *Releases* page.
* **On a Windows PC:** `scripts\build-windows.bat` (needs Python 3.10+, Node.js 18+ and internet). Output: `desktop\dist`.
* **On a Mac:** `scripts/build-mac.command` (needs Python 3, Node.js and internet). Output: `desktop/dist`.

The Windows installer installs with one click, adds desktop and Start menu shortcuts and opens SmartAttend.
The Mac app carries its own SQL Server driver, so it connects to 192.168.27.31 without installing anything else.
The installers are not code-signed: Windows may say "Windows protected your PC" (choose *More info*, then
*Run anyway*); on a Mac, right-click SmartAttend and choose *Open* the first time.

To make an installed app use the central server instead of its built-in service, create
`desktop.json` in the app's data folder (`%APPDATA%\SmartAttend` on Windows,
`~/Library/Application Support/SmartAttend` on Mac) containing `{"serverUrl": "http://SERVER-IP:8765"}`.

## Project layout

```
backend/   Python service: db.py (database adapter), engine.py (attendance rules),
           insights.py (anomaly detection), assistant.py (questions), exports.py, app.py (API)
frontend/  The interface: index.html, styles.css, app.js (no build step, works offline)
desktop/   Electron shell for the Windows app
scripts/   Run and build scripts
sql/       Helper scripts for SQL Server
```

## Attendance rules

- **Shift for a day**: monthly roster (`UserShifts`) → department shift for the month (`DepartmentShifts`) → the employee's shift → the department's shift.
- **Late**: first punch after shift start plus `InThreshold` minutes. **Left early**: last punch before shift end minus `OutThreshold`.
- **Weekly off and half day**: `TimeTable.OffDay`, `OffDay2`, `HalfDay` (1 = Sunday … 7 = Saturday; switchable in Settings).
- **Absent**: a working day with no punch, no leave and no holiday.
- **No punch-out**: only one punch that day. Evening-shift punches after midnight count toward the previous day.

These live in `backend/engine.py`.

## Speed
Days are worked out once and kept in memory, and the last 35 days are prepared in
the background when SmartAttend starts. Tested with 5,600 staff and 600,000 punches:
the overview opens in under a tenth of a second after start-up.
