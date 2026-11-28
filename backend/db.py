"""
Database adapter for the PTV `Biometric` database (SQL Server) and the demo copy (SQLite).

Table and column names below come from the SQL inside the old AttendanceReport.exe.
If the live database differs, change SCHEMA only. Every value from a user is
passed as a parameter (?), never pasted into SQL text.
"""
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("SMARTATTEND_DATA") or os.path.join(HERE, "data")   # must be writable
CONFIG_PATH = os.environ.get("SMARTATTEND_CONFIG") or os.path.join(DATA_DIR, "config.json")

SCHEMA = {
    "Centers":     {"table": "Centers", "id": "ID", "name": "CenterName"},
    "Channels":    {"table": "Channels", "id": "ID", "name": "ChannelName", "center": "CenterID"},
    "Departments": {"table": "Departments", "id": "ID", "name": "DepartmentName", "parent": "ParentID", "tt": "TimeTableID"},
    "TimeTable":   {"table": "TimeTable", "id": "ID", "name": "Name", "start": "StartTime", "end": "EndTime",
                    "hd_start": "HalfDayStartTime", "hd_end": "HalfDayEndTime", "halfday": "HalfDay",
                    "off1": "OffDay", "off2": "OffDay2", "late": "InThreshold", "early": "OutThreshold"},
    "Employe":     {"table": "Employe", "pno": "PNo", "name": "Name", "title": "Title", "dept": "DepartmentID", "tt": "TimeTableID"},
    "CheckInOut":  {"table": "CheckInOut", "pno": "PNo", "time": "CheckTime", "type": "CheckType",
                    "sensor": "SensorID", "serial": "SerialNo", "user": "UserID"},
    "Leaves":      {"table": "Leaves", "id": "ID", "name": "Name"},
    "ShiftOverwrite": {"table": "ShiftOverwrite", "pno": "UserID", "date": "ActiveDate", "start": "StartTime",
                       "end": "EndTime", "type": "Type", "comments": "Comments"},
    "UserShifts":  {"table": "UserShifts", "pno": "UserID", "date": "ActiveDate", "tt": "TimeTableID", "endday": "EndDay", "type": "Type"},
    "DepartmentShifts": {"table": "DepartmentShifts", "dept": "DepartmentID", "date": "ActiveDate", "tt": "TimeTableID"},
    "GazettedLeaves": {"table": "GazettedLeaves", "id": "ID", "date": "LeaveDate", "name": "LeaveName",
                       "double": "DoubleOverTime", "centers": "CenterIDs"},
    "Users":       {"table": "Users", "id": "ID", "name": "Name", "full": "FullName", "password": "Password",
                    "channel": "ChannelID", "center": "CenterID", "role": "RoleID", "enabled": "Enabled"},
    "UsersHistory": {"table": "UsersHistory", "id": "ID", "name": "Name", "full": "FullName", "channel": "ChannelID",
                     "center": "CenterID", "role": "RoleID", "date": "ChangeDate"},
    "UserDepartments": {"table": "UserDepartments", "user": "UserID", "dept": "DepartmentID"},
    "Roles":       {"table": "Roles", "id": "ID", "name": "RoleName"},
    "Notifications": {"table": "Notifications", "id": "ID", "type": "Type", "from": "NotificationFrom", "to": "NotificationTo",
                      "message": "Message", "date": "NotificationDate", "active": "IsActive", "ack": "AcknowledgedDate"},
}
SA_TABLES = ["SA_Requests", "SA_Files", "SA_AuditLog", "SA_RolePermissions", "SA_Passwords", "SA_Notes"]

DEFAULT_CONFIG = {
    "mode": "demo",
    "sqlserver": {"server": "192.168.27.31", "database": "Biometric", "user": "", "password": "", "driver": "auto", "trusted": False},
    "ai": {"anthropic_api_key": "", "model": "claude-sonnet-5-5"},
    "device_offline_hours": 24,
    "allow_writes": None,              # None = on for demo data, off for SQL Server until switched on in Settings
    "overtime": {"threshold_min": 30, "round_to_min": 0},
    "leave_quota": {},                 # {"<Leaves.ID>": days per year}; names containing "casual" default to 21
    "code_behaviour": {},              # {"<Leaves.ID>": leave|absent|off|overtime|halfday|times}
    "offday_convention": "sun1",       # TimeTable.OffDay: "sun1" = 1 Sunday..7 Saturday, "mon0" = 0 Monday..6 Sunday
}


def load_config():
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, encoding="utf-8") as f:
            saved = json.load(f)
        for k, v in saved.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            else:
                cfg[k] = v
    if not cfg["sqlserver"].get("server"):
        cfg["sqlserver"]["server"] = DEFAULT_CONFIG["sqlserver"]["server"]
    return cfg


def save_config(cfg):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def writes_allowed(cfg):
    v = cfg.get("allow_writes")
    return (cfg.get("mode") != "sqlserver") if v is None else bool(v)


DRIVER_PREFERENCE = ["ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "ODBC Driver 13 for SQL Server",
                     "SQL Server Native Client 11.0", "SQL Server"]


def pick_driver(pref):
    if pref and pref != "auto":
        return pref
    import pyodbc
    have = pyodbc.drivers()
    for d in DRIVER_PREFERENCE:
        if d in have:
            return d
    raise RuntimeError("No SQL Server ODBC driver found on this PC. Install 'ODBC Driver 17 for SQL Server' from Microsoft.")


def _sqlserver_conn_str(s):
    drv = pick_driver(s.get("driver"))
    parts = [f"DRIVER={{{drv}}}", f"SERVER={s['server']}", f"DATABASE={s['database']}"]
    if s.get("trusted"):
        parts.append("Trusted_Connection=yes")
    else:
        parts += [f"UID={s['user']}", f"PWD={s['password']}"]
    if drv.startswith("ODBC Driver"):
        parts.append("TrustServerCertificate=yes")
    return ";".join(parts)


def _norm(v):
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, (bytes, bytearray, memoryview)):
        return bytes(v)
    return v


_BUILD_LOCK = threading.Lock()


class _QmarkCursor:
    """Lets pymssql run the same '?' queries as pyodbc and sqlite."""
    def __init__(self, cur):
        self._c = cur

    def execute(self, sql, params=()):
        return self._c.execute(sql.replace("%", "%%").replace("?", "%s"), tuple(params) if params else None)

    def __getattr__(self, k):
        return getattr(self._c, k)


class Database:
    def __init__(self, cfg=None):
        self.cfg = cfg or load_config()
        self.mode = self.cfg.get("mode", "demo")
        self._local = threading.local()
        self._tables = None
        self.driver = "sqlite" if self.mode != "sqlserver" else "pyodbc"

    @property
    def sqlserver(self):
        return self.mode == "sqlserver"

    def _connect(self):
        if self.sqlserver:
            s = self.cfg["sqlserver"]
            try:
                import pyodbc
                conn_str = _sqlserver_conn_str(s)       # raises RuntimeError when no ODBC driver is installed
                self.driver = "pyodbc"
                return pyodbc.connect(conn_str, timeout=8)
            except (ImportError, RuntimeError) as first:
                try:
                    import pymssql                      # bundled in the Mac app: needs no separate driver
                except ImportError:
                    raise RuntimeError(str(first) if isinstance(first, RuntimeError) else
                                       "No SQL Server driver found. Install 'ODBC Driver 18 for SQL Server' from Microsoft.")
                self.driver = "pymssql"
                kw = {"server": s["server"], "database": s["database"], "login_timeout": 8, "timeout": 120, "charset": "UTF-8"}
                if not s.get("trusted"):
                    kw.update(user=s["user"], password=s["password"])
                return pymssql.connect(**kw)
        path = os.path.join(DATA_DIR, "demo.db")
        with _BUILD_LOCK:                      # first start: only one thread builds the demo database
            if not os.path.exists(path):
                from seed_demo import build
                tmp = path + ".building"
                build(tmp)
                os.replace(tmp, path)
        return sqlite3.connect(path, check_same_thread=False, timeout=15)

    @property
    def con(self):
        c = getattr(self._local, "con", None)
        if c is None:
            c = self._connect()
            self._local.con = c
        return c

    def dt(self, v):
        """Value for a date/datetime column. pyodbc gets a real datetime (no day/month confusion)."""
        if isinstance(v, str):
            v = datetime.strptime(v[:19], "%Y-%m-%d %H:%M:%S") if len(v) > 10 else datetime.strptime(v[:10], "%Y-%m-%d")
        elif isinstance(v, date) and not isinstance(v, datetime):
            v = datetime(v.year, v.month, v.day)
        return v if self.sqlserver else v.strftime("%Y-%m-%d %H:%M:%S")

    def cursor(self):
        cur = self.con.cursor()
        return _QmarkCursor(cur) if self.driver == "pymssql" else cur

    def query(self, sql, params=()):
        cur = self.cursor()
        cur.execute(sql, params)
        cols = [d[0] for d in cur.description] if cur.description else []
        return [{k: _norm(v) for k, v in zip(cols, r)} for r in cur.fetchall()]

    @contextmanager
    def tx(self):
        """Runs several writes as one: all succeed or none are kept."""
        con = self.con
        cur = self.cursor()
        try:
            yield cur
            con.commit()
        except Exception:
            con.rollback()
            raise

    def insert_id(self, cur, sql, params):
        """INSERT into a table with an identity ID column and return the new ID."""
        if self.driver == "pymssql":
            cur.execute(sql, params)
            return int(cur.lastrowid)
        if self.sqlserver:
            cur.execute(sql + "; SELECT CAST(SCOPE_IDENTITY() AS INT)", params)
            cur.nextset()
            return int(cur.fetchone()[0])
        cur.execute(sql, params)
        return cur.lastrowid

    def tables(self):
        if self._tables is None:
            if self.sqlserver:
                rows = self.query("SELECT TABLE_NAME AS t FROM INFORMATION_SCHEMA.TABLES")
            else:
                rows = self.query("SELECT name AS t FROM sqlite_master WHERE type='table'")
            self._tables = {r["t"].lower() for r in rows}
        return self._tables

    def has(self, table):
        return table.lower() in self.tables()

    def test(self):
        self.query("SELECT 1 AS ok")
        return True

    def columns(self):
        out = {}
        if self.sqlserver:
            for r in self.query("SELECT TABLE_SCHEMA AS s, TABLE_NAME AS t, COLUMN_NAME AS c, DATA_TYPE AS d "
                                "FROM INFORMATION_SCHEMA.COLUMNS ORDER BY TABLE_NAME, ORDINAL_POSITION"):
                name = r["t"] if r["s"] in ("dbo", None) else f"{r['s']}.{r['t']}"
                out.setdefault(name, []).append((r["c"], r["d"]))
        else:
            for t in self.query("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"):
                cur = self.cursor()
                cur.execute(f'PRAGMA table_info("{t["name"]}")')
                out[t["name"]] = [(c[1], c[2] or "") for c in cur.fetchall()]
        return out


OPTIONAL = {("TimeTable", "hd_start"): "half days are ignored", ("TimeTable", "hd_end"): "half days are ignored",
            ("TimeTable", "halfday"): "half days are ignored", ("TimeTable", "early"): "15 minutes is used",
            ("Users", "enabled"): "all users are treated as enabled", ("UsersHistory", None): "user changes are not kept in history",
            ("DepartmentShifts", None): "department shifts are not used", ("UserShifts", None): "monthly rosters are not used",
            ("Notifications", None): "notifications are off", ("Channels", None): "not needed"}


def schema_check(db):
    real = db.columns()
    lower = {t.lower(): t for t in real}
    report = []
    for key, m in SCHEMA.items():
        t = lower.get(m["table"].lower())
        cols = {c.lower() for c, _ in real.get(t, [])}
        item = {"key": key, "table": m["table"], "found": bool(t), "columns": [], "note": "" if t else OPTIONAL.get((key, None), "required")}
        for k, col in m.items():
            if k == "table":
                continue
            ok = bool(t) and col.lower() in cols
            entry = {"key": k, "column": col, "found": ok}
            if not ok and t:
                entry["note"] = OPTIONAL.get((key, k), "required")
                cand = [c for c, _ in real.get(t, []) if col.lower()[:4] in c.lower() or c.lower()[:4] in col.lower()]
                if cand:
                    entry["suggest"] = cand[:3]
            item["columns"].append(entry)
        report.append(item)
    sa = {t: t.lower() in lower for t in SA_TABLES}
    return report, real, sa


def reference_names(db):
    """Names of stations, departments, shifts and leave types: organisation settings only, no staff data."""
    out = {}
    for key, cols in [("Centers", ("id", "name")), ("Channels", ("id", "name")), ("Roles", ("id", "name")),
                      ("Leaves", ("id", "name")), ("TimeTable", ("id", "name", "start", "end", "off1", "off2", "late"))]:
        m = SCHEMA[key]
        try:
            out[key] = db.query(f"SELECT {', '.join(m[c] + ' AS ' + c for c in cols)} FROM {m['table']}")
        except Exception:
            out[key] = None
    d = SCHEMA["Departments"]
    try:
        out["Departments"] = db.query(f"SELECT {d['id']} AS id, {d['name']} AS name, {d['parent']} AS parent FROM {d['table']}")
    except Exception:
        out["Departments"] = None
    return out


def schema_text(real, report, sa, refs=None):
    lines = ["SmartAttend database structure report",
             "Table and column names, plus names of stations, departments, shifts and leave types.",
             "No employee, attendance or password data is included.", "", "== Mapping check =="]
    for r in report:
        miss = [c for c in r["columns"] if not c["found"]]
        status = "OK" if r["found"] and not miss else ("TABLE MISSING" if not r["found"] else "MISSING: " + ", ".join(
            c["column"] + (f" (similar: {'/'.join(c['suggest'])})" if c.get("suggest") else "") for c in miss))
        lines.append(f"{r['table']:<18} {status}")
    lines += ["", "== SmartAttend tables ==", *[f"{t:<20} {'present' if ok else 'not created yet'}" for t, ok in sa.items()]]
    if refs:
        lines += ["", "== Reference names =="]
        for k, rows in refs.items():
            lines.append(f"{k}: " + ("(not readable)" if rows is None else "; ".join(
                " ".join(str(v) for v in r.values() if v is not None) for r in rows[:400])))
    lines += ["", "== All tables =="]
    for t, cols in real.items():
        lines.append(f"{t}: " + ", ".join(f"{c} {d}" for c, d in cols))
    return "\n".join(lines)


def normalize_time(v):
    """'08:00', '08:00:00', '1899-12-30 08:00:00' or a time object -> 'HH:MM'"""
    if v is None or v == "":
        return None
    s = str(v)
    if " " in s:
        s = s.split(" ")[1]
    if "T" in s:
        s = s.split("T")[1]
    return s[:5]
