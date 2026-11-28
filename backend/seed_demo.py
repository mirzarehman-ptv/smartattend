"""
Builds a demo SQLite database with the SAME structure as the PTV `Biometric`
SQL Server database (table and column names taken from the SQL inside the old
AttendanceReport.exe), filled with sample data for the 13 PTV stations.

Run:  python seed_demo.py            -> creates data/demo.db
"""
import os
import random
import sqlite3
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(os.environ.get("SMARTATTEND_DATA") or os.path.join(HERE, "data"), "demo.db")

SCHEMA = """
CREATE TABLE Centers       (ID INTEGER PRIMARY KEY, CenterName TEXT NOT NULL);
CREATE TABLE Channels      (ID INTEGER PRIMARY KEY, ChannelName TEXT NOT NULL, CenterID INTEGER);
CREATE TABLE Departments   (ID INTEGER PRIMARY KEY, DepartmentName TEXT NOT NULL, ParentID INTEGER DEFAULT 0, TimeTableID INTEGER);
CREATE TABLE TimeTable     (ID INTEGER PRIMARY KEY AUTOINCREMENT, Name TEXT, StartTime TEXT, EndTime TEXT,
                            HalfDayStartTime TEXT, HalfDayEndTime TEXT, HalfDay INTEGER DEFAULT 0,
                            OffDay INTEGER DEFAULT 0, OffDay2 INTEGER DEFAULT 0, InThreshold INTEGER DEFAULT 15, OutThreshold INTEGER DEFAULT 15);
CREATE TABLE Employe       (PNo INTEGER PRIMARY KEY, Name TEXT, Title TEXT, DepartmentID INTEGER, TimeTableID INTEGER);
CREATE TABLE CheckInOut    (PNo TEXT, CheckTime TEXT, CheckType TEXT, SensorID TEXT, SerialNo TEXT, UserID INTEGER);
CREATE INDEX ix_cio_time ON CheckInOut(CheckTime);
CREATE INDEX ix_cio_pno  ON CheckInOut(PNo, CheckTime);
CREATE TABLE Leaves        (ID INTEGER PRIMARY KEY, Name TEXT);
CREATE TABLE ShiftOverwrite (UserID INTEGER, ActiveDate TEXT, StartTime TEXT, EndTime TEXT, Type INTEGER, Comments TEXT);
CREATE INDEX ix_so ON ShiftOverwrite(ActiveDate, UserID);
CREATE TABLE UserShifts    (UserID INTEGER, ActiveDate TEXT, TimeTableID INTEGER, EndDay INTEGER, Type INTEGER);
CREATE TABLE DepartmentShifts (DepartmentID INTEGER, ActiveDate TEXT, TimeTableID INTEGER);
CREATE TABLE GazettedLeaves (ID INTEGER PRIMARY KEY AUTOINCREMENT, LeaveDate TEXT, LeaveName TEXT, DoubleOverTime INTEGER DEFAULT 0, CenterIDs TEXT);
CREATE TABLE Roles         (ID INTEGER PRIMARY KEY, RoleName TEXT);
CREATE TABLE Actions       (ID INTEGER PRIMARY KEY, Action TEXT);
CREATE TABLE RoleActions   (RoleID INTEGER, ActionID INTEGER);
CREATE TABLE Users         (ID INTEGER PRIMARY KEY AUTOINCREMENT, Name TEXT, FullName TEXT, Password TEXT,
                            ChannelID INTEGER, CenterID INTEGER, RoleID INTEGER, Enabled INTEGER DEFAULT 1, Online INTEGER DEFAULT 0);
CREATE TABLE UsersHistory  (ID INTEGER, Name TEXT, FullName TEXT, ChannelID INTEGER, CenterID INTEGER, RoleID INTEGER, ChangeDate TEXT);
CREATE TABLE UserDepartments (UserID INTEGER, DepartmentID INTEGER);
CREATE TABLE Notifications (ID INTEGER PRIMARY KEY AUTOINCREMENT, Type INTEGER, NotificationFrom TEXT, NotificationTo TEXT,
                            Message TEXT, NotificationDate TEXT, IsActive INTEGER DEFAULT 1, AcknowledgedDate TEXT);
CREATE TABLE Attachments   (PNo INTEGER, ActiveDate TEXT, Data BLOB, Length INTEGER, Name TEXT);
CREATE TABLE ActivityLog   (UID INTEGER, LogTime TEXT, ActivityID INTEGER, Activity TEXT);
"""

# SmartAttend's own tables (see sql/smartattend-tables.sql for the SQL Server version)
SA_SCHEMA = """
CREATE TABLE SA_Requests (ID INTEGER PRIMARY KEY AUTOINCREMENT, Kind TEXT, PNo INTEGER, DateFrom TEXT, DateTo TEXT,
                          Code INTEGER, InTime TEXT, OutTime TEXT, Reason TEXT, ApprovedByName TEXT, Status TEXT,
                          RequestedBy INTEGER, RequestedAt TEXT, DecidedBy INTEGER, DecidedAt TEXT, DecisionNote TEXT, Applied TEXT);
CREATE TABLE SA_Files    (ID INTEGER PRIMARY KEY AUTOINCREMENT, RequestID INTEGER, FileName TEXT, MimeType TEXT, Size INTEGER,
                          Data BLOB, UploadedBy INTEGER, UploadedAt TEXT);
CREATE TABLE SA_AuditLog (ID INTEGER PRIMARY KEY AUTOINCREMENT, LogTime TEXT, UserID INTEGER, UserName TEXT, Action TEXT,
                          Entity TEXT, EntityKey TEXT, Details TEXT);
CREATE TABLE SA_RolePermissions (RoleID INTEGER, Permission TEXT);
CREATE TABLE SA_Passwords (UserID INTEGER PRIMARY KEY, Hash TEXT, ChangedAt TEXT);
CREATE TABLE SA_Notes (Kind TEXT, KeyText TEXT, Value TEXT, ChangedBy TEXT, ChangedAt TEXT);
"""

STATIONS = ["PTV Headquarter Islamabad", "PTV News Islamabad", "Pakistan TV Islamabad", "PTV Home Islamabad",
            "PTV Sports Islamabad", "PTV Film and Drama Academy Islamabad", "Peshawar", "Lahore", "Multan",
            "Karachi", "CSO Karachi", "Quetta", "AJK TV Kashmir"]
CODES = ["HQ", "NWS", "PTV", "HOM", "SPT", "FDA", "PES", "LAH", "MUL", "KAR", "CSO", "QUE", "AJK"]
CHANNELS = ["PTV Home", "PTV News", "PTV Sports", "PTV World", "PTV National"]
DEPTS = ["News", "Programmes", "Engineering", "Sports", "Administration", "Finance"]
TITLES = {
    "News": ["Reporter", "News Editor", "Producer", "Cameraman", "Anchor"],
    "Programmes": ["Producer", "Assistant Producer", "Script Writer", "Floor Manager"],
    "Engineering": ["Engineer", "Technician", "Sr. Engineer", "Transmission Operator"],
    "Sports": ["Sports Reporter", "Producer", "Cameraman"],
    "Administration": ["Admin Officer", "Assistant", "Clerk", "Driver"],
    "Finance": ["Accounts Officer", "Accountant", "Auditor"],
}
FIRST = ["Ahmed", "Ali", "Usman", "Bilal", "Hamza", "Imran", "Kashif", "Naveed", "Fahad", "Zeeshan",
         "Asad", "Faisal", "Tariq", "Waqas", "Saad", "Junaid", "Adnan", "Shahid", "Rizwan", "Kamran",
         "Ayesha", "Fatima", "Sana", "Hina", "Maryam", "Nida", "Rabia", "Saima", "Amna", "Iqra",
         "Mehwish", "Zainab", "Sadia", "Farah", "Uzma", "Nadia", "Sobia", "Khadija", "Hira", "Bushra"]
LAST = ["Khan", "Malik", "Qureshi", "Sheikh", "Butt", "Chaudhry", "Awan", "Abbasi", "Raza", "Hussain",
        "Siddiqui", "Mirza", "Baig", "Javed", "Iqbal", "Shah", "Rana", "Akhtar", "Bhatti", "Memon",
        "Baloch", "Yousafzai", "Afridi", "Durrani", "Kazmi", "Naqvi", "Ansari", "Hashmi"]

# OffDay / HalfDay use 1 = Sunday ... 7 = Saturday (Windows/MFC day-of-week); 0 = none
TIMETABLES = [
    (1, "General (09:00-17:00)", "09:00:00", "17:00:00", "09:00:00", "13:00:00", 0, 7, 1, 15, 15),
    (2, "Morning A (08:00-16:00, off Sun)", "08:00:00", "16:00:00", None, None, 0, 1, 0, 10, 10),
    (3, "Morning B (08:00-16:00, off Tue)", "08:00:00", "16:00:00", None, None, 0, 3, 0, 10, 10),
    (4, "Evening A (15:00-23:00, off Mon)", "15:00:00", "23:00:00", None, None, 0, 2, 0, 10, 10),
    (5, "Evening B (15:00-23:00, off Thu)", "15:00:00", "23:00:00", None, None, 0, 5, 0, 10, 10),
]
LEAVE_CODES = [(1, "Casual Leave"), (2, "Earned Leave"), (3, "Medical Leave"), (4, "Maternity Leave"),
               (20, "Weekly Off"), (21, "Mark Absent"), (22, "Mark Overtime"), (23, "Ignore Duty"),
               (24, "Late or Early Check In/Out"), (25, "Half Day"), (28, "Official Duty")]
ROLES = [(1, "Administration"), (2, "Station Manager"), (3, "Department Head"), (4, "HR Officer"), (5, "Viewer")]


def _dow1(d):
    """Python weekday (Mon=0) -> 1 = Sunday ... 7 = Saturday"""
    return (d.weekday() + 1) % 7 + 1


def build(db_path=DB_PATH, days=75, seed=42, scale=1):
    rnd = random.Random(seed)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    if os.path.exists(db_path):
        os.remove(db_path)
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA + SA_SCHEMA)

    con.executemany("INSERT INTO Centers VALUES (?,?)", list(enumerate(STATIONS, 1)))
    con.executemany("INSERT INTO Channels VALUES (?,?,?)", [(i, n, 1) for i, n in enumerate(CHANNELS, 1)])
    con.executemany("INSERT INTO TimeTable VALUES (?,?,?,?,?,?,?,?,?,?,?)", TIMETABLES)
    con.executemany("INSERT INTO Leaves VALUES (?,?)", LEAVE_CODES)
    con.executemany("INSERT INTO Roles VALUES (?,?)", ROLES)
    con.executemany("INSERT INTO Actions VALUES (?,?)", [(1, "View reports"), (2, "Add leave"), (3, "Edit shifts"), (4, "Manage users")])
    con.executemany("INSERT INTO RoleActions VALUES (?,?)", [(1, 1), (1, 2), (1, 3), (1, 4), (2, 1), (2, 2), (3, 1), (4, 1), (4, 2), (5, 1)])

    # departments: one root per station (ParentID 0), sections under it
    depts, did = [], 100
    for sid, name in enumerate(STATIONS, 1):
        depts.append((sid, name, 0, 1))
    sections = []
    for sid in range(1, len(STATIONS) + 1):
        names = DEPTS if sid not in (6,) else ["Programmes", "Administration", "Finance"]
        for dn in names:
            did += 1
            depts.append((did, dn, sid, 1))
            sections.append((did, dn, sid))
    con.executemany("INSERT INTO Departments VALUES (?,?,?,?)", depts)

    employees, pno, used = [], 10000, set()
    big = {1: 3, 2: 3, 8: 3, 10: 3}
    for d_id, d_name, sid in sections:
        for _ in range((rnd.randint(3, 6) + big.get(sid, 0)) * scale):
            pno += rnd.randint(1, 9)
            nm = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
            while nm in used and rnd.random() > .05:
                nm = f"{rnd.choice(FIRST)} {rnd.choice(LAST)}"
            used.add(nm)
            tt = rnd.choice([2, 3, 4, 5, 1]) if d_name in ("News", "Engineering", "Sports") else 1
            prof = {"punctual": rnd.betavariate(8, 2), "absent": rnd.choice([.02, .03, .04, .06, .1]),
                    "ot": rnd.random() < .2, "forget": rnd.random() < .08, "early": rnd.random() < .3}
            employees.append({"pno": pno, "name": nm, "title": rnd.choice(TITLES[d_name]), "dept": d_id, "tt": tt,
                              "sid": sid, "dname": d_name, "p": prof})
    for e in rnd.sample(employees, 14):
        e["p"]["punctual"] = .25
    con.executemany("INSERT INTO Employe VALUES (?,?,?,?,?)", [(e["pno"], e["name"], e["title"], e["dept"], e["tt"]) for e in employees])

    end = date.today() - timedelta(days=1)
    start = end - timedelta(days=days - 1)
    month1 = end.replace(day=1)
    last_day = ((month1 + timedelta(days=32)).replace(day=1) - timedelta(days=1)).day

    # rosters this month: Lahore engineering moved to evening; Karachi sports department on Morning A
    roster = {}
    lahore_eng = next(d for d in sections if d[2] == 8 and d[1] == "Engineering")[0]
    karachi_sports = next(d for d in sections if d[2] == 10 and d[1] == "Sports")[0]
    for e in employees:
        if e["dept"] == lahore_eng:
            roster[e["pno"]] = 4
            con.execute("INSERT INTO UserShifts VALUES (?,?,?,?,?)", (e["pno"], month1.isoformat() + " 00:00:00", 4, last_day, 1))
    con.execute("INSERT INTO DepartmentShifts VALUES (?,?,?)", (karachi_sports, month1.isoformat() + " 00:00:00", 2))

    gaz = {date(2026, 11, 9): ("Iqbal Day", "0"), date(2026, 10, 1): ("Regional holiday", ",9,10,11,")}
    for d, (n, c) in gaz.items():
        con.execute("INSERT INTO GazettedLeaves (LeaveDate,LeaveName,DoubleOverTime,CenterIDs) VALUES (?,?,?,?)", (d.isoformat() + " 00:00:00", n, 1, c))

    tt_map = {t[0]: t for t in TIMETABLES}
    devices = {sid: [(str(sid * 10 + i), f"ZK2016{CODES[sid - 1]}{i:02d}") for i in range(1, (3 if sid in (1, 8, 10) else 2))]
               for sid in range(1, len(STATIONS) + 1)}
    offline_sid, offline_from = 13, end - timedelta(days=2)
    by_sid = {}
    for e in employees:
        by_sid.setdefault(e["sid"], []).append(e)
    buddy = []
    for sid in (8, 9):
        a, b = rnd.sample([x for x in by_sid[sid] if x["tt"] == 1], 2)
        buddy.append((a["pno"], b["pno"]))
    buddy_b = {b for _, b in buddy}

    punches, overrides = [], []
    day = start
    while day <= end:
        for e in employees:
            tid = e["tt"]
            if day >= month1:
                if e["pno"] in roster:
                    tid = roster[e["pno"]]
                elif e["dept"] == karachi_sports:
                    tid = 2
            tt = tt_map[tid]
            if _dow1(day) in (tt[7], tt[8]):
                continue
            g = gaz.get(day)
            if g and (g[1] == "0" or f",{e['sid']}," in g[1]) and not (tid != 1 and rnd.random() < .35):
                continue
            if e["sid"] == offline_sid and day >= offline_from:
                continue
            p = e["p"]
            if rnd.random() < p["absent"]:
                if rnd.random() < .6:
                    code = rnd.choice([1, 1, 1, 2, 3])
                    overrides.append((e["pno"], day.isoformat() + " 00:00:00", None, None, code, "Approved by department head"))
                continue
            sh = datetime.combine(day, datetime.strptime(tt[2], "%H:%M:%S").time())
            eh = datetime.combine(day, datetime.strptime(tt[3], "%H:%M:%S").time())
            arrive = sh - timedelta(minutes=rnd.randint(2, 25)) if rnd.random() < p["punctual"] else sh + timedelta(minutes=int(rnd.expovariate(1 / 28)) + 6)
            if p["early"] and rnd.random() < .5:
                arrive = sh - timedelta(minutes=rnd.randint(30, 60))
            if p["ot"] and rnd.random() < .6:
                leave = eh + timedelta(minutes=rnd.randint(40, 180))
            elif rnd.random() < .07:
                leave = eh - timedelta(minutes=rnd.randint(30, 90))
            else:
                leave = eh + timedelta(minutes=rnd.randint(-5, 25))
            arrive += timedelta(seconds=rnd.randint(0, 59))
            leave += timedelta(seconds=rnd.randint(0, 59))
            sensor, serial = rnd.choice(devices[e["sid"]])
            if e["pno"] in buddy_b and rnd.random() < .7:
                continue
            punches.append((str(e["pno"]), arrive.strftime("%Y-%m-%d %H:%M:%S"), "0", sensor, serial, 0))
            if not (p["forget"] and rnd.random() < .3):
                punches.append((str(e["pno"]), leave.strftime("%Y-%m-%d %H:%M:%S"), "1", sensor, serial, 0))
            for a, b in buddy:
                if a == e["pno"] and rnd.random() < .7:
                    punches.append((str(b), (arrive + timedelta(seconds=rnd.randint(4, 25))).strftime("%Y-%m-%d %H:%M:%S"), "0", sensor, serial, 0))
                    punches.append((str(b), (leave + timedelta(seconds=rnd.randint(4, 25))).strftime("%Y-%m-%d %H:%M:%S"), "1", sensor, serial, 0))
        day += timedelta(days=1)

    for e in rnd.sample(employees, 25):   # manual entries, CheckType 10 as in the old software
        d = start + timedelta(days=rnd.randint(0, days - 1))
        punches.append((str(e["pno"]), f"{d.isoformat()} 09:00:00", "10", "0", "", 1))
    for e in rnd.sample(employees, 12):   # official duty with times
        d = start + timedelta(days=rnd.randint(0, days - 1))
        overrides.append((e["pno"], d.isoformat() + " 00:00:00", f"{d.isoformat()} 09:00:00", f"{d.isoformat()} 17:00:00", 28, "Out-station coverage"))

    punches.sort(key=lambda r: r[1])
    con.executemany("INSERT INTO CheckInOut VALUES (?,?,?,?,?,?)", punches)
    con.executemany("INSERT INTO ShiftOverwrite VALUES (?,?,?,?,?,?)", overrides)

    # users (the old software stores plain-text passwords)
    heads = []
    users = [("admin", "System Administrator", "admin123", 1, 1, 1),
             ("lahore", "Lahore Station Manager", "lahore123", 1, 8, 2),
             ("newshead", "Head of News, HQ", "head123", 2, 1, 3),
             ("hr", "HR Officer", "hr12345", 1, 1, 4)]
    for u in users:
        con.execute("INSERT INTO Users (Name,FullName,Password,ChannelID,CenterID,RoleID,Enabled,Online) VALUES (?,?,?,?,?,?,1,0)", u)
    news_hq = next(d for d in sections if d[2] == 1 and d[1] == "News")[0]
    news_nws = next(d for d in sections if d[2] == 2 and d[1] == "News")[0]
    con.executemany("INSERT INTO UserDepartments VALUES (?,?)", [(3, news_hq), (3, news_nws)])
    perms = {1: ["view_all", "amend", "approve", "request", "employees", "shifts", "holidays", "users", "settings", "audit"],
             2: ["amend", "request", "approve"], 3: ["approve", "request"], 4: ["view_all", "request", "amend", "employees"], 5: []}
    con.executemany("INSERT INTO SA_RolePermissions VALUES (?,?)", [(r, p) for r, ps in perms.items() for p in ps])
    con.commit()
    con.close()
    return {"employees": len(employees), "punches": len(punches), "overrides": len(overrides),
            "from": start.isoformat(), "to": end.isoformat()}


if __name__ == "__main__":
    print(build())
