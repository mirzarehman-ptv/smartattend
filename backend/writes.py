"""
Everything that changes the database. Each change:
  * is written in the same format the old AttendanceReport software uses, so both programs see it
  * runs inside one transaction
  * is recorded in SA_AuditLog (who, when, what, before/after)
"""
import json
from datetime import date, datetime, timedelta

from werkzeug.security import check_password_hash, generate_password_hash

from db import SCHEMA as S, writes_allowed

PERMISSIONS = {
    "view_all": "See every station",
    "request": "Send amendments for approval",
    "amend": "Make amendments directly",
    "approve": "Approve amendments",
    "employees": "Add, edit and transfer employees",
    "shifts": "Manage shifts and rosters",
    "holidays": "Manage gazetted holidays",
    "users": "Manage users and roles",
    "settings": "Change settings",
    "audit": "View the audit log",
}
MAX_FILE = 5 * 1024 * 1024
MAX_DAYS = 31


class WriteError(Exception):
    """A change that cannot be made; the message is shown to the user."""


# ------------------------------------------------------------------ helpers
def now():
    return datetime.now().replace(microsecond=0)


def require_writes(db, cfg):
    if not writes_allowed(cfg):
        raise WriteError("Changes are switched off. An administrator can switch them on in Settings after checking the database structure.")
    if not db.has("SA_AuditLog"):
        raise WriteError("The SmartAttend tables are not in the database yet. Ask IT to run sql/smartattend-tables.sql, then try again.")


def audit(db, cur, user, action, entity, key, details=None):
    cur.execute("INSERT INTO SA_AuditLog (LogTime, UserID, UserName, Action, Entity, EntityKey, Details) VALUES (?,?,?,?,?,?,?)",
                (db.dt(now()), user["id"], user["name"], action, entity, str(key),
                 json.dumps(details, default=str, ensure_ascii=False) if details is not None else None))


def notify(db, cur, from_id, to_id, message):
    if not db.has(S["Notifications"]["table"]) or not to_id or to_id == from_id:
        return
    n = S["Notifications"]
    cur.execute(f"INSERT INTO {n['table']} ({n['type']},{n['from']},{n['to']},{n['message']},{n['date']},{n['active']}) VALUES (?,?,?,?,?,1)",
                (1, str(from_id), str(to_id), message[:500], db.dt(now())))


def time_value(db, day, hhmm):
    """A time on a given date, as the old software stores ShiftOverwrite/CheckInOut times."""
    h, m = map(int, hhmm.split(":"))
    return db.dt(datetime(day.year, day.month, day.day, h, m))


def shift_time_value(db, hhmm):
    h, m = map(int, hhmm.split(":"))
    return datetime(1900, 1, 1, h, m) if db.sqlserver else f"{h:02d}:{m:02d}:00"


def parse_date(s):
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except ValueError:
        raise WriteError("Enter a valid date.")


def parse_hhmm(s, label):
    s = (s or "").strip()
    try:
        h, m = map(int, s.split(":")[:2])
        assert 0 <= h < 24 and 0 <= m < 60
        return f"{h:02d}:{m:02d}"
    except (ValueError, AssertionError):
        raise WriteError(f"Enter {label} as hours:minutes, for example 09:15.")


# ------------------------------------------------------------------ users, permissions, scope
def role_permissions(db, role_id, role_name):
    if db.has("SA_RolePermissions"):
        rows = db.query("SELECT Permission AS p FROM SA_RolePermissions WHERE RoleID = ?", (role_id,))
        if rows:
            return sorted({r["p"] for r in rows if r["p"] in PERMISSIONS})
    n = (role_name or "").lower()
    if "admin" in n:
        return sorted(PERMISSIONS)
    if "head" in n:
        return ["approve", "request"]
    if "hr" in n:
        return ["view_all", "request", "amend", "employees"]
    if "manager" in n:
        return ["request", "amend", "approve"]
    return []


def load_user(db, engine, uid):
    u, r = S["Users"], S["Roles"]
    rows = db.query(f"SELECT {u['id']} AS id, {u['name']} AS login, {u['full']} AS name, {u['center']} AS center_id, "
                    f"{u['role']} AS role FROM {u['table']} WHERE {u['id']} = ?", (uid,))
    if not rows:
        return None
    user = rows[0]
    role = db.query(f"SELECT {r['name']} AS n FROM {r['table']} WHERE {r['id']} = ?", (user["role"],))
    user["role_name"] = role[0]["n"] if role else ""
    user["name"] = user["name"] or user["login"]
    user["perms"] = role_permissions(db, user["role"], user["role_name"])
    ref = engine.ref()
    user["station"] = ref["c2s"].get(user["center_id"])
    # no "See every station" permission and no station set: show nothing rather than everything
    user["scope"] = None if "view_all" in user["perms"] else (user["station"] or -1)
    ud = S["UserDepartments"]
    try:
        user["depts"] = [x["d"] for x in db.query(f"SELECT {ud['dept']} AS d FROM {ud['table']} WHERE {ud['user']} = ?", (uid,))]
    except Exception:
        user["depts"] = []
    return user


def can_see(engine, user, emp):
    return user["scope"] is None or emp["center"] == user["scope"] or approves(engine, user, emp)


def approves(engine, user, emp):
    """Department heads approve for the departments assigned to them in UserDepartments (and the sections under them)."""
    if "approve" not in user["perms"]:
        return False
    if "view_all" in user["perms"]:
        return True
    depts = engine.ref()["depts"]
    if user["depts"]:
        return any(engine._under(emp["dept"], d, depts) for d in user["depts"])
    return emp["center"] == user["station"]


def approvers_for(db, engine, emp):
    u = S["Users"]
    out = []
    for r in db.query(f"SELECT {u['id']} AS id FROM {u['table']}"):
        usr = load_user(db, engine, r["id"])
        if usr and "approve" in usr["perms"] and "view_all" not in usr["perms"] and approves(engine, usr, emp):
            out.append(usr["id"])
    return out


def check_login(db, username, password, local_store):
    u = S["Users"]
    cols = f"{u['id']} AS id, {u['password']} AS pw"
    try:
        rows = db.query(f"SELECT {cols}, {u['enabled']} AS enabled FROM {u['table']} WHERE {u['name']} = ?", (username,))
    except Exception:
        rows = db.query(f"SELECT {cols}, 1 AS enabled FROM {u['table']} WHERE {u['name']} = ?", (username,))
    if not rows or rows[0]["enabled"] in (0, False):
        return None
    r = rows[0]
    h = None
    if db.has("SA_Passwords"):
        x = db.query("SELECT Hash AS h FROM SA_Passwords WHERE UserID = ?", (r["id"],))
        h = x[0]["h"] if x else None
    h = h or local_store.get(str(r["id"]))
    if h:
        return r["id"] if check_password_hash(h, password) else None
    stored = str(r["pw"] or "")
    if stored.startswith(("pbkdf2:", "scrypt:")):
        return r["id"] if check_password_hash(stored, password) else None
    return r["id"] if stored and stored == password else None   # the old software compares plain text, case-sensitive


# ------------------------------------------------------------------ amendments (leave, day codes, missing punches)
def _quota_check(engine, emp, code, dates, extra_pending=0):
    quota = engine.ref()["quotas"].get(code)
    if quota is None:
        return
    for year in sorted({d.year for d in dates}):
        used = engine.leave_used(year, {emp["pno"]}).get(emp["pno"], {}).get(code, 0)
        want = sum(1 for d in dates if d.year == year)
        if used + want > quota:
            name = engine.ref()["codes"][code]["name"]
            left = max(0, quota - used)
            raise WriteError(f"{emp['name']} has used {used} of {quota} {name} days in {year}. "
                             f"Only {left} more can be given." if left else
                             f"{emp['name']} has used all {quota} {name} days for {year}.")


def _validate(engine, user, data):
    ref = engine.ref()
    try:
        pno = int(data.get("pno"))
    except (TypeError, ValueError):
        raise WriteError("Choose an employee.")
    emp = ref["employees"].get(pno)
    if not emp or not can_see(engine, user, emp):
        raise WriteError("That employee was not found in your stations.")
    kind = data.get("kind")
    d1 = parse_date(data.get("date_from"))
    d2 = parse_date(data.get("date_to") or data.get("date_from"))
    if d2 < d1:
        raise WriteError("The end date is before the start date.")
    if (d2 - d1).days + 1 > MAX_DAYS:
        raise WriteError(f"One entry can cover at most {MAX_DAYS} days. Split it into two.")
    reason = (data.get("reason") or "").strip()
    if len(reason) < 3:
        raise WriteError("Write the reason for this entry.")
    out = {"pno": pno, "emp": emp, "kind": kind, "d1": d1, "d2": d2, "reason": reason[:400],
           "approved_by": (data.get("approved_by") or "").strip()[:120], "code": None, "in": None, "out": None}
    if kind == "punch":
        if d1 != d2:
            raise WriteError("A missing punch is for one day.")
        out["in"] = parse_hhmm(data.get("in_time"), "the in time") if data.get("in_time") else None
        out["out"] = parse_hhmm(data.get("out_time"), "the out time") if data.get("out_time") else None
        if not out["in"] and not out["out"]:
            raise WriteError("Enter the in time, the out time, or both.")
    elif kind == "code":
        try:
            code = int(data.get("code"))
        except (TypeError, ValueError):
            raise WriteError("Choose what to record.")
        cd = ref["codes"].get(code)
        if not cd:
            raise WriteError("That leave or code does not exist.")
        out["code"] = code
        if cd["behaviour"] in ("times",) or (cd["behaviour"] == "duty" and (data.get("in_time") or data.get("out_time"))):
            out["in"] = parse_hhmm(data.get("in_time"), "the start time") if data.get("in_time") else None
            out["out"] = parse_hhmm(data.get("out_time"), "the end time") if data.get("out_time") else None
            if cd["behaviour"] == "times" and not (out["in"] or out["out"]):
                raise WriteError("Enter the corrected time.")
        if cd["behaviour"] == "leave":
            _quota_check(engine, emp, code, [out["d1"] + timedelta(days=i) for i in range((out["d2"] - out["d1"]).days + 1)])
    else:
        raise WriteError("Choose leave/code or missing punch.")
    return out


def _dates(v):
    return [v["d1"] + timedelta(days=i) for i in range((v["d2"] - v["d1"]).days + 1)]


def _apply(db, cur, user, v):
    """Writes the amendment the way the old software does. Returns what was written, for undo."""
    applied = []
    if v["kind"] == "punch":
        c = S["CheckInOut"]
        for t in (v["in"], v["out"]):
            if not t:
                continue
            tv = time_value(db, v["d1"], t)
            cur.execute(f"INSERT INTO {c['table']} ({c['pno']},{c['time']},{c['type']},{c['sensor']},{c['serial']},{c['user']}) "
                        f"VALUES (?,?,?,?,?,?)", (str(v["pno"]), tv, "10", "0", "", user["id"]))
            applied.append({"table": "CheckInOut", "time": f"{v['d1'].isoformat()} {t}:00"})
    else:
        so = S["ShiftOverwrite"]
        comment = v["reason"] + (f" (approved by {v['approved_by']})" if v["approved_by"] else "")
        for d in _dates(v):
            exists = db.query(f"SELECT COUNT(*) AS n FROM {so['table']} WHERE {so['pno']} = ? AND {so['date']} = ? AND {so['type']} = ?",
                              (v["pno"], db.dt(d), v["code"]))[0]["n"]
            if exists:
                continue
            st = time_value(db, d, v["in"]) if v["in"] else None
            en = time_value(db, d, v["out"]) if v["out"] else None
            cur.execute(f"INSERT INTO {so['table']} ({so['pno']},{so['date']},{so['start']},{so['end']},{so['type']},{so['comments']}) "
                        f"VALUES (?,?,?,?,?,?)", (v["pno"], db.dt(d), st, en, v["code"], comment[:250]))
            applied.append({"table": "ShiftOverwrite", "date": d.isoformat(), "type": v["code"]})
    return applied


def _req_from_row(r):
    return {"pno": int(r["PNo"]), "kind": r["Kind"], "d1": parse_date(r["DateFrom"]), "d2": parse_date(r["DateTo"]),
            "reason": r["Reason"] or "", "approved_by": r["ApprovedByName"] or "", "code": r["Code"],
            "in": r["InTime"], "out": r["OutTime"]}


def create_request(db, engine, cfg, user, data, files):
    require_writes(db, cfg)
    if "request" not in user["perms"] and "amend" not in user["perms"]:
        raise WriteError("Your role cannot make amendments.")
    v = _validate(engine, user, data)
    direct = bool(data.get("apply_now")) and "amend" in user["perms"]
    if direct and not v["approved_by"]:
        raise WriteError("Write who approved this (the department head).")
    for f in files:
        if len(f["data"]) > MAX_FILE:
            raise WriteError(f"{f['name']} is larger than 5 MB.")
    with db.tx() as cur:
        rid = db.insert_id(cur, "INSERT INTO SA_Requests (Kind, PNo, DateFrom, DateTo, Code, InTime, OutTime, Reason, ApprovedByName, Status, "
                                "RequestedBy, RequestedAt) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                           (v["kind"], v["pno"], v["d1"].isoformat(), v["d2"].isoformat(), v["code"], v["in"], v["out"], v["reason"],
                            v["approved_by"], "pending", user["id"], db.dt(now())))
        for f in files:
            cur.execute("INSERT INTO SA_Files (RequestID, FileName, MimeType, Size, Data, UploadedBy, UploadedAt) VALUES (?,?,?,?,?,?,?)",
                        (rid, f["name"][:200], f["mime"][:100], len(f["data"]), f["data"], user["id"], db.dt(now())))
        what = describe(engine, v)
        if direct:
            applied = _apply(db, cur, user, v)
            cur.execute("UPDATE SA_Requests SET Status = 'applied', DecidedBy = ?, DecidedAt = ?, Applied = ? WHERE ID = ?",
                        (user["id"], db.dt(now()), json.dumps(applied), rid))
            audit(db, cur, user, "amendment applied", "Request", rid, {"what": what, "approved_by": v["approved_by"], "written": applied})
        else:
            audit(db, cur, user, "amendment requested", "Request", rid, {"what": what})
            for a in approvers_for(db, engine, v["emp"]):
                notify(db, cur, user["id"], a, f"Approval needed: {what}")
    engine.invalidate(_dates(v))
    return {"id": rid, "status": "applied" if direct else "pending", "what": what}


def describe(engine, v):
    emp = v["emp"] if "emp" in v else engine.ref()["employees"].get(v["pno"], {"name": str(v["pno"])})
    span = v["d1"].strftime("%d %b %Y") + ("" if v["d1"] == v["d2"] else " to " + v["d2"].strftime("%d %b %Y"))
    if v["kind"] == "punch":
        t = " and ".join(x for x in [f"in {v['in']}" if v["in"] else "", f"out {v['out']}" if v["out"] else ""] if x)
        return f"Missing punch for {emp['name']} ({v['pno']}) on {span}: {t}"
    cd = engine.ref()["codes"].get(v["code"], {"name": f"code {v['code']}"})
    t = f" ({v['in'] or ''}–{v['out'] or ''})" if v["in"] or v["out"] else ""
    return f"{cd['name']} for {emp['name']} ({v['pno']}), {span}{t}"


def decide(db, engine, cfg, user, rid, approve, note):
    require_writes(db, cfg)
    rows = db.query("SELECT * FROM SA_Requests WHERE ID = ?", (rid,))
    if not rows:
        raise WriteError("That amendment was not found.")
    r = rows[0]
    if r["Status"] != "pending":
        raise WriteError("This amendment has already been decided.")
    emp = engine.ref()["employees"].get(int(r["PNo"]))
    if not emp or not approves(engine, user, emp):
        raise WriteError("You can't approve amendments for this employee.")
    v = _req_from_row(r)
    v["emp"] = emp
    if not v["approved_by"]:
        v["approved_by"] = user["name"]
    what = describe(engine, v)
    with db.tx() as cur:
        if approve:
            if v["kind"] == "code" and engine.ref()["codes"].get(v["code"], {}).get("behaviour") == "leave":
                _quota_check(engine, emp, v["code"], _dates(v))
            applied = _apply(db, cur, user, v)
            cur.execute("UPDATE SA_Requests SET Status='applied', DecidedBy=?, DecidedAt=?, DecisionNote=?, Applied=?, ApprovedByName=? WHERE ID=?",
                        (user["id"], db.dt(now()), (note or "")[:300], json.dumps(applied), v["approved_by"], rid))
            audit(db, cur, user, "amendment approved", "Request", rid, {"what": what, "written": applied, "note": note})
        else:
            cur.execute("UPDATE SA_Requests SET Status='rejected', DecidedBy=?, DecidedAt=?, DecisionNote=? WHERE ID=?",
                        (user["id"], db.dt(now()), (note or "")[:300], rid))
            audit(db, cur, user, "amendment rejected", "Request", rid, {"what": what, "note": note})
        notify(db, cur, user["id"], r["RequestedBy"], f"{'Approved' if approve else 'Rejected'}: {what}" + (f". {note}" if note else ""))
    engine.invalidate(_dates(v))
    return {"status": "applied" if approve else "rejected"}


def undo(db, engine, cfg, user, rid):
    require_writes(db, cfg)
    if "amend" not in user["perms"]:
        raise WriteError("Your role cannot undo amendments.")
    rows = db.query("SELECT * FROM SA_Requests WHERE ID = ?", (rid,))
    if not rows or rows[0]["Status"] != "applied":
        raise WriteError("Only an applied amendment can be undone.")
    r = rows[0]
    v = _req_from_row(r)
    emp = engine.ref()["employees"].get(v["pno"])
    if not emp or not can_see(engine, user, emp):
        raise WriteError("That employee is not in your stations.")
    applied = json.loads(r["Applied"] or "[]")
    c, so = S["CheckInOut"], S["ShiftOverwrite"]
    with db.tx() as cur:
        for a in applied:
            if a["table"] == "CheckInOut":
                cur.execute(f"DELETE FROM {c['table']} WHERE {c['pno']} = ? AND {c['time']} = ? AND {c['type']} = '10'",
                            (str(v["pno"]), db.dt(a["time"])))
            else:
                cur.execute(f"DELETE FROM {so['table']} WHERE {so['pno']} = ? AND {so['date']} = ? AND {so['type']} = ?",
                            (v["pno"], db.dt(a["date"]), a["type"]))
        cur.execute("UPDATE SA_Requests SET Status='undone' WHERE ID=?", (rid,))
        audit(db, cur, user, "amendment undone", "Request", rid, {"what": describe(engine, {**v, "emp": emp}), "removed": applied})
    engine.invalidate(_dates(v))
    return {"status": "undone"}


def _sop_delay(r):
    """SOP HPP/271/2171 clause v: a forgotten punch is reported the next day. Working days late beyond that."""
    from sop import request_delay
    if r["Kind"] != "punch" and r["Code"]:
        return 0
    return max(0, request_delay(r["DateFrom"], r["RequestedAt"]) - 1)


def list_requests(db, engine, user, status=None, pno=None, limit=300):
    sql, params = "SELECT ID, Kind, PNo, DateFrom, DateTo, Code, InTime, OutTime, Reason, ApprovedByName, Status, RequestedBy, RequestedAt, " \
                  "DecidedBy, DecidedAt, DecisionNote FROM SA_Requests WHERE 1=1", []
    if status:
        sql += " AND Status = ?"
        params.append(status)
    if pno:
        sql += " AND PNo = ?"
        params.append(int(pno))
    sql += " ORDER BY ID DESC"
    rows = db.query(sql, params)
    files = {}
    if rows:
        for f in db.query("SELECT ID, RequestID, FileName, Size FROM SA_Files"):
            files.setdefault(f["RequestID"], []).append({"id": f["ID"], "name": f["FileName"], "size": f["Size"]})
    names = user_names(db)
    ref = engine.ref()
    out = []
    for r in rows:
        emp = ref["employees"].get(int(r["PNo"]))
        if not emp or not can_see(engine, user, emp):
            continue
        v = _req_from_row(r)
        v["emp"] = emp
        out.append({"id": r["ID"], "kind": r["Kind"], "pno": emp["pno"], "name": emp["name"], "station": emp["center_name"],
                    "dept": emp["dept_name"], "from": str(r["DateFrom"])[:10], "to": str(r["DateTo"])[:10],
                    "code": r["Code"], "code_name": ref["codes"].get(r["Code"], {}).get("name") if r["Code"] else "Missing punch",
                    "in": r["InTime"], "out": r["OutTime"], "reason": r["Reason"], "approved_by": r["ApprovedByName"],
                    "status": r["Status"], "requested_by": names.get(r["RequestedBy"], "?"), "requested_at": str(r["RequestedAt"])[:16],
                    "decided_by": names.get(r["DecidedBy"]), "decided_at": str(r["DecidedAt"] or "")[:16], "note": r["DecisionNote"],
                    "what": describe(engine, v), "files": files.get(r["ID"], []),
                    "days_late": _sop_delay(r), "can_decide": r["Status"] == "pending" and approves(engine, user, emp),
                    "can_undo": r["Status"] == "applied" and "amend" in user["perms"]})
        if len(out) >= limit:
            break
    return out


def user_names(db):
    u = S["Users"]
    return {r["id"]: r["n"] or r["l"] for r in db.query(f"SELECT {u['id']} AS id, {u['full']} AS n, {u['name']} AS l FROM {u['table']}")}


# ------------------------------------------------------------------ holidays
def save_holiday(db, engine, cfg, user, data):
    require_writes(db, cfg)
    if "holidays" not in user["perms"]:
        raise WriteError("Your role cannot change holidays.")
    d = parse_date(data.get("date"))
    name = (data.get("name") or "").strip()
    if not name:
        raise WriteError("Write the holiday's name.")
    ref = engine.ref()
    stations = [int(s) for s in data.get("stations") or []]
    if data.get("all") or not stations:
        cids = "0"
    else:
        ids = sorted({ref["s2c"].get(s, s) for s in stations})
        cids = "," + ",".join(str(i) for i in ids) + ","
    g = S["GazettedLeaves"]
    with db.tx() as cur:
        if data.get("id"):
            old = db.query(f"SELECT {g['date']} AS d, {g['name']} AS n FROM {g['table']} WHERE {g['id']} = ?", (int(data["id"]),))
            cur.execute(f"UPDATE {g['table']} SET {g['date']}=?, {g['name']}=?, {g['double']}=?, {g['centers']}=? WHERE {g['id']}=?",
                        (db.dt(d), name, 1 if data.get("double") else 0, cids, int(data["id"])))
            audit(db, cur, user, "holiday changed", "Holiday", data["id"], {"what": _hol_what(ref, d, name, cids, data.get("double")),
                                                                            "before": old[0] if old else None})
            dates = [d] + ([parse_date(old[0]["d"])] if old else [])
        else:
            cur.execute(f"INSERT INTO {g['table']} ({g['date']},{g['name']},{g['double']},{g['centers']}) VALUES (?,?,?,?)",
                        (db.dt(d), name, 1 if data.get("double") else 0, cids))
            audit(db, cur, user, "holiday added", "Holiday", d.isoformat(), {"what": _hol_what(ref, d, name, cids, data.get("double"))})
            dates = [d]
    engine.invalidate(ref=True)
    return {"ok": True}


def _hol_what(ref, d, name, cids, double):
    st = "all stations" if cids == "0" else ", ".join(ref["center_rows"].get(int(x), x) for x in cids.strip(",").split(",") if x)
    return f"{name} on {d.strftime('%d %b %Y')} for {st}" + (", double pay" if double else "")


def delete_holiday(db, engine, cfg, user, hid):
    require_writes(db, cfg)
    if "holidays" not in user["perms"]:
        raise WriteError("Your role cannot change holidays.")
    g = S["GazettedLeaves"]
    old = db.query(f"SELECT {g['date']} AS d, {g['name']} AS n FROM {g['table']} WHERE {g['id']} = ?", (hid,))
    with db.tx() as cur:
        cur.execute(f"DELETE FROM {g['table']} WHERE {g['id']} = ?", (hid,))
        audit(db, cur, user, "holiday deleted", "Holiday", hid, {"what": f"{old[0]['n']} on {str(old[0]['d'])[:10]}" if old else str(hid)})
    engine.invalidate(ref=True)
    return {"ok": True}


# ------------------------------------------------------------------ shifts
def _offday_value(cfg, py_weekday):
    if py_weekday in (None, "", -1):
        return 0
    w = int(py_weekday)
    return w if cfg.get("offday_convention") == "mon0" else (w + 1) % 7 + 1


def save_timetable(db, engine, cfg, user, data):
    require_writes(db, cfg)
    if "shifts" not in user["perms"]:
        raise WriteError("Your role cannot change shifts.")
    name = (data.get("name") or "").strip()
    if not name:
        raise WriteError("Write a name for the shift.")
    st, en = parse_hhmm(data.get("start"), "the start time"), parse_hhmm(data.get("end"), "the end time")
    late, early = int(data.get("late") or 15), int(data.get("early") or 15)
    offs = [x for x in (data.get("offdays") or []) if x not in (None, "")][:2]
    off1, off2 = (_offday_value(cfg, offs[0]) if len(offs) > 0 else 0), (_offday_value(cfg, offs[1]) if len(offs) > 1 else 0)
    half = data.get("halfday")
    hd = _offday_value(cfg, half) if half not in (None, "") else 0
    hs = parse_hhmm(data.get("hd_start"), "the half-day start") if hd and data.get("hd_start") else None
    he = parse_hhmm(data.get("hd_end"), "the half-day end") if hd and data.get("hd_end") else None
    t = S["TimeTable"]
    vals = (name, shift_time_value(db, st), shift_time_value(db, en), shift_time_value(db, hs) if hs else None,
            shift_time_value(db, he) if he else None, hd, off1, off2, late, early)
    with db.tx() as cur:
        if data.get("id"):
            cur.execute(f"UPDATE {t['table']} SET {t['name']}=?, {t['start']}=?, {t['end']}=?, {t['hd_start']}=?, {t['hd_end']}=?, "
                        f"{t['halfday']}=?, {t['off1']}=?, {t['off2']}=?, {t['late']}=?, {t['early']}=? WHERE {t['id']}=?", vals + (int(data["id"]),))
            audit(db, cur, user, "shift changed", "TimeTable", data["id"], {"what": f"{name}: {st}-{en}, late after {late} min, early before end {early} min"})
        else:
            cur.execute(f"INSERT INTO {t['table']} ({t['name']},{t['start']},{t['end']},{t['hd_start']},{t['hd_end']},{t['halfday']},"
                        f"{t['off1']},{t['off2']},{t['late']},{t['early']}) VALUES (?,?,?,?,?,?,?,?,?,?)", vals)
            audit(db, cur, user, "shift added", "TimeTable", name, {"what": f"{name}: {st}-{en}, late after {late} min"})
    engine.invalidate(ref=True)
    return {"ok": True}


def _month(m):
    try:
        y, mo = map(int, str(m).split("-")[:2])
        first = date(y, mo, 1)
    except ValueError:
        raise WriteError("Choose a month.")
    nxt = (first + timedelta(days=32)).replace(day=1)
    return first, nxt


def set_roster(db, engine, cfg, user, data):
    """Monthly shift for employees (UserShifts) or a whole department (DepartmentShifts), like the old software."""
    require_writes(db, cfg)
    if "shifts" not in user["perms"]:
        raise WriteError("Your role cannot change rosters.")
    first, nxt = _month(data.get("month"))
    tid = data.get("tt")
    tid = int(tid) if tid not in (None, "", "default") else None
    if tid is not None and tid not in engine.ref()["timetables"]:
        raise WriteError("That shift does not exist.")
    days = [first + timedelta(days=i) for i in range((nxt - first).days)]
    with db.tx() as cur:
        if data.get("dept"):
            dept = int(data["dept"])
            dsh = S["DepartmentShifts"]
            cur.execute(f"DELETE FROM {dsh['table']} WHERE {dsh['dept']} = ? AND {dsh['date']} >= ? AND {dsh['date']} < ?",
                        (dept, db.dt(first), db.dt(nxt)))
            if tid is not None:
                cur.execute(f"INSERT INTO {dsh['table']} ({dsh['dept']},{dsh['date']},{dsh['tt']}) VALUES (?,?,?)", (dept, db.dt(first), tid))
            ref = engine.ref()
            audit(db, cur, user, "department shift set", "Department", dept, {"what": f"{ref['centers'].get(ref['depts'].get(dept, {}).get('station'), '')} / "
                  f"{ref['depts'].get(dept, {}).get('path', dept)} works {ref['timetables'].get(tid, {}).get('name', 'their usual shifts')} in {first.strftime('%B %Y')}"})
        else:
            u = S["UserShifts"]
            pnos = [int(p) for p in data.get("pnos") or []]
            if not pnos:
                raise WriteError("Choose at least one employee.")
            for p in pnos:
                emp = engine.ref()["employees"].get(p)
                if not emp or not can_see(engine, user, emp):
                    raise WriteError(f"Employee {p} is not in your stations.")
                cur.execute(f"DELETE FROM {u['table']} WHERE {u['pno']} = ? AND {u['date']} >= ? AND {u['date']} < ?", (p, db.dt(first), db.dt(nxt)))
                if tid is not None:
                    cur.execute(f"INSERT INTO {u['table']} ({u['pno']},{u['date']},{u['tt']},{u['endday']},{u['type']}) VALUES (?,?,?,?,?)",
                                (p, db.dt(first), tid, days[-1].day, 1))
            names = ", ".join(engine.ref()["employees"][p]["name"] for p in pnos[:5]) + (f" and {len(pnos) - 5} more" if len(pnos) > 5 else "")
            audit(db, cur, user, "monthly shift set", "Employees", ",".join(map(str, pnos[:50])),
                  {"what": f"{names}: {engine.ref()['timetables'].get(tid, {}).get('name', 'back to usual shift')} in {first.strftime('%B %Y')}"})
    engine.invalidate(days)
    return {"ok": True}


# ------------------------------------------------------------------ employees
def save_employee(db, engine, cfg, user, data, new=False):
    require_writes(db, cfg)
    if "employees" not in user["perms"]:
        raise WriteError("Your role cannot change employees.")
    e = S["Employe"]
    ref = engine.ref()
    try:
        pno = int(data.get("pno"))
    except (TypeError, ValueError):
        raise WriteError("Personal number (PNo) must be a number.")
    name, title = (data.get("name") or "").strip(), (data.get("title") or "").strip()
    if not name:
        raise WriteError("Write the employee's name.")
    tid = int(data["tt"]) if data.get("tt") not in (None, "") else None
    with db.tx() as cur:
        if new:
            if pno in ref["employees"]:
                raise WriteError(f"PNo {pno} already belongs to {ref['employees'][pno]['name']}.")
            dept = int(data.get("dept") or 0)
            if dept not in ref["depts"]:
                raise WriteError("Choose a department.")
            if user["scope"] and ref["depts"][dept]["station"] != user["scope"]:
                raise WriteError("You can only add employees to your own station.")
            cur.execute(f"INSERT INTO {e['table']} ({e['pno']},{e['name']},{e['title']},{e['dept']},{e['tt']}) VALUES (?,?,?,?,?)",
                        (pno, name, title, dept, tid))
            audit(db, cur, user, "employee added", "Employee", pno, {"what": f"{name} ({pno}), {title}, {ref['centers'].get(ref['depts'][dept]['station'], '')} / {ref['depts'][dept]['path']}"})
        else:
            emp = ref["employees"].get(pno)
            if not emp or not can_see(engine, user, emp):
                raise WriteError("That employee was not found in your stations.")
            cur.execute(f"UPDATE {e['table']} SET {e['name']}=?, {e['title']}=?, {e['tt']}=? WHERE {e['pno']}=?", (name, title, tid, pno))
            tts = ref["timetables"]
            audit(db, cur, user, "employee changed", "Employee", pno,
                  {"what": f"{emp['name']} ({pno}): " + "; ".join(x for x in [
                      f"name {emp['name']} → {name}" if name != emp["name"] else "", f"designation {emp['title']} → {title}" if title != (emp["title"] or "") else "",
                      f"shift {tts.get(emp['tt'], {}).get('name', '-')} → {tts.get(tid, {}).get('name', '-')}" if tid != emp["tt"] else ""] if x) or "no change"})
    engine.invalidate(ref=True)
    return {"ok": True}


def transfer(db, engine, cfg, user, data):
    require_writes(db, cfg)
    if "employees" not in user["perms"]:
        raise WriteError("Your role cannot transfer employees.")
    ref = engine.ref()
    pnos = [int(p) for p in data.get("pnos") or []]
    dept = int(data.get("dept") or 0)
    if not pnos:
        raise WriteError("Choose at least one employee.")
    if dept not in ref["depts"]:
        raise WriteError("Choose the department to transfer to.")
    to = ref["depts"][dept]
    to_name = f"{ref['centers'].get(to['station'], '')} / {to['path']}"
    e = S["Employe"]
    with db.tx() as cur:
        for p in pnos:
            emp = ref["employees"].get(p)
            if not emp or not can_see(engine, user, emp):
                raise WriteError(f"Employee {p} is not in your stations.")
            if emp["dept"] == dept:
                continue
            cur.execute(f"UPDATE {e['table']} SET {e['dept']} = ? WHERE {e['pno']} = ?", (dept, p))
            frm = f"{emp['center_name']} / {emp['dept_name']}"
            audit(db, cur, user, "employee transferred", "Employee", p, {"name": emp["name"], "from": frm, "to": to_name})
            msg = f"Employee [{emp['name']}] personal no [{p}], designation [{emp['title']}] has been transfered from {frm} to {to_name}."
            for uid in station_admins(db, engine, to["station"]) + station_admins(db, engine, emp["center"]):
                notify(db, cur, user["id"], uid, msg)
    engine.invalidate(ref=True)
    return {"ok": True}


def station_admins(db, engine, station):
    u = S["Users"]
    out = []
    for r in db.query(f"SELECT {u['id']} AS id FROM {u['table']}"):
        usr = load_user(db, engine, r["id"])
        if usr and usr["station"] == station and ("amend" in usr["perms"] or "employees" in usr["perms"]):
            out.append(usr["id"])
    return out


# ------------------------------------------------------------------ users and roles
def list_users(db, engine):
    u, r = S["Users"], S["Roles"]
    try:
        rows = db.query(f"SELECT {u['id']} AS id, {u['name']} AS login, {u['full']} AS name, {u['center']} AS center, "
                        f"{u['channel']} AS channel, {u['role']} AS role, {u['enabled']} AS enabled FROM {u['table']}")
    except Exception:
        rows = db.query(f"SELECT {u['id']} AS id, {u['name']} AS login, {u['full']} AS name, {u['center']} AS center, "
                        f"{u['channel']} AS channel, {u['role']} AS role, 1 AS enabled FROM {u['table']}")
    roles = {x["id"]: x["n"] for x in db.query(f"SELECT {r['id']} AS id, {r['name']} AS n FROM {r['table']}")}
    ud = S["UserDepartments"]
    depts = {}
    try:
        for x in db.query(f"SELECT {ud['user']} AS u, {ud['dept']} AS d FROM {ud['table']}"):
            depts.setdefault(x["u"], []).append(x["d"])
    except Exception:
        pass
    ref = engine.ref()
    for x in rows:
        x["role_name"] = roles.get(x["role"], "-")
        x["center_name"] = ref["center_rows"].get(x["center"], "-")
        x["depts"] = depts.get(x["id"], [])
        x["dept_names"] = [f"{ref['centers'].get(ref['depts'][d]['station'], '')} / {ref['depts'][d]['path']}" for d in x["depts"] if d in ref["depts"]]
        x["enabled"] = x["enabled"] not in (0, False)
    return sorted(rows, key=lambda x: (x["name"] or x["login"] or "").lower()), roles


def save_user(db, engine, cfg, user, data, local_store):
    require_writes(db, cfg)
    if "users" not in user["perms"]:
        raise WriteError("Your role cannot manage users.")
    u, h, ud = S["Users"], S["UsersHistory"], S["UserDepartments"]
    login = (data.get("login") or "").strip()
    full = (data.get("name") or "").strip()
    if not login or not full:
        raise WriteError("Write the username and full name.")
    role, center = int(data.get("role") or 0), int(data.get("center") or 0)
    channel = int(data.get("channel") or 1)
    pw = data.get("password") or ""
    legacy = bool(data.get("legacy_password"))
    if pw and len(pw) < 8:
        raise WriteError("Use a password of at least 8 characters.")
    uid = int(data["id"]) if data.get("id") else None
    clash = db.query(f"SELECT {u['id']} AS id FROM {u['table']} WHERE {u['name']} = ?", (login,))
    if clash and clash[0]["id"] != uid:
        raise WriteError(f"The username {login} is already taken.")
    with db.tx() as cur:
        if uid:
            cur.execute(f"UPDATE {u['table']} SET {u['name']}=?, {u['full']}=?, {u['channel']}=?, {u['center']}=?, {u['role']}=? WHERE {u['id']}=?",
                        (login, full, channel, center, role, uid))
            action = "user changed"
        else:
            if not pw:
                raise WriteError("Set a password for the new user.")
            uid = db.insert_id(cur, f"INSERT INTO {u['table']} ({u['name']},{u['full']},{u['password']},{u['channel']},{u['center']},{u['role']}) "
                                    f"VALUES (?,?,?,?,?,?)", (login, full, pw if legacy else "", channel, center, role))
            action = "user added"
        if "enabled" in data:
            try:
                cur.execute(f"UPDATE {u['table']} SET {u['enabled']}=? WHERE {u['id']}=?", (1 if data["enabled"] else 0, uid))
            except Exception:
                pass
        if pw:
            _set_password(db, cur, uid, pw, local_store)
            if legacy:
                cur.execute(f"UPDATE {u['table']} SET {u['password']}=? WHERE {u['id']}=?", (pw, uid))
        if db.has(ud["table"]) and "depts" in data:
            cur.execute(f"DELETE FROM {ud['table']} WHERE {ud['user']} = ?", (uid,))
            for d in data.get("depts") or []:
                cur.execute(f"INSERT INTO {ud['table']} ({ud['user']},{ud['dept']}) VALUES (?,?)", (uid, int(d)))
        if db.has(h["table"]):
            cur.execute(f"INSERT INTO {h['table']} ({h['id']},{h['name']},{h['full']},{h['channel']},{h['center']},{h['role']},{h['date']}) "
                        f"VALUES (?,?,?,?,?,?,?)", (uid, login, full, channel, center, role, db.dt(now())))
        audit(db, cur, user, action, "User", uid, {"what": f"{full} ({login})" + (", password set" if pw else "") +
                                                    (", also for the old software" if pw and legacy else "") +
                                                    (", switched off" if "enabled" in data and not data["enabled"] else "")})
    return {"id": uid}


def _set_password(db, cur, uid, pw, local_store):
    hsh = generate_password_hash(pw)
    if db.has("SA_Passwords"):
        cur.execute("DELETE FROM SA_Passwords WHERE UserID = ?", (uid,))
        cur.execute("INSERT INTO SA_Passwords (UserID, Hash, ChangedAt) VALUES (?,?,?)", (uid, hsh, db.dt(now())))
    else:
        local_store[str(uid)] = hsh


def change_own_password(db, cfg, user, new, local_store):
    if len(new) < 8:
        raise WriteError("Use at least 8 characters.")
    if db.has("SA_Passwords") and writes_allowed(cfg):
        with db.tx() as cur:
            _set_password(db, cur, user["id"], new, local_store)
            audit(db, cur, user, "password changed", "User", user["id"])
    else:
        local_store[str(user["id"])] = generate_password_hash(new)


def save_role(db, engine, cfg, user, data):
    require_writes(db, cfg)
    if "users" not in user["perms"]:
        raise WriteError("Your role cannot manage roles.")
    r = S["Roles"]
    perms = [p for p in data.get("perms") or [] if p in PERMISSIONS]
    with db.tx() as cur:
        rid = int(data["id"]) if data.get("id") else None
        if not rid:
            name = (data.get("name") or "").strip()
            if not name:
                raise WriteError("Write the role's name.")
            rid = db.insert_id(cur, f"INSERT INTO {r['table']} ({r['name']}) VALUES (?)", (name,))
        if rid == user["role"] and "users" not in perms:
            raise WriteError("You can't remove user management from your own role.")
        cur.execute("DELETE FROM SA_RolePermissions WHERE RoleID = ?", (rid,))
        for p in perms:
            cur.execute("INSERT INTO SA_RolePermissions (RoleID, Permission) VALUES (?,?)", (rid, p))
        audit(db, cur, user, "role permissions set", "Role", rid, {"what": f"Role {rid}: " + (", ".join(PERMISSIONS[p] for p in perms) or "no permissions")})
    return {"id": rid}


def roles_with_perms(db):
    r = S["Roles"]
    roles = db.query(f"SELECT {r['id']} AS id, {r['name']} AS name FROM {r['table']}")
    for x in roles:
        x["perms"] = role_permissions(db, x["id"], x["name"])
    return roles


# ------------------------------------------------------------------ notifications and audit
def my_notifications(db, user):
    n = S["Notifications"]
    if not db.has(n["table"]):
        return []
    names = user_names(db)
    rows = db.query(f"SELECT {n['id']} AS id, {n['message']} AS msg, {n['date']} AS at, {n['from']} AS frm FROM {n['table']} "
                    f"WHERE {n['active']} = 1 AND {n['type']} = 1 AND {n['to']} = ? ORDER BY {n['date']} DESC", (str(user["id"]),))
    for r in rows:
        try:
            r["from"] = names.get(int(r["frm"]), "")
        except (TypeError, ValueError):
            r["from"] = ""
        r["at"] = str(r["at"])[:16]
    return rows[:100]


def ack_notification(db, user, nid):
    n = S["Notifications"]
    with db.tx() as cur:
        if nid == "all":
            cur.execute(f"UPDATE {n['table']} SET {n['active']}=0, {n['ack']}=? WHERE {n['to']}=? AND {n['active']}=1", (db.dt(now()), str(user["id"])))
        else:
            cur.execute(f"UPDATE {n['table']} SET {n['active']}=0, {n['ack']}=? WHERE {n['id']}=? AND {n['to']}=?", (db.dt(now()), int(nid), str(user["id"])))


def audit_log(db, q=None, user_id=None, entity=None, d1=None, d2=None, limit=500):
    sql, p = "SELECT ID, LogTime, UserID, UserName, Action, Entity, EntityKey, Details FROM SA_AuditLog WHERE 1=1", []
    if user_id:
        sql += " AND UserID = ?"
        p.append(int(user_id))
    if entity:
        sql += " AND Entity = ?"
        p.append(entity)
    if d1:
        sql += " AND LogTime >= ?"
        p.append(db.dt(parse_date(d1)))
    if d2:
        sql += " AND LogTime < ?"
        p.append(db.dt(parse_date(d2) + timedelta(days=1)))
    sql += " ORDER BY ID DESC"
    rows = db.query(sql, p)
    ql = (q or "").lower()
    out = []
    for r in rows:
        if ql and ql not in json.dumps(r, default=str).lower():
            continue
        r["LogTime"] = str(r["LogTime"])[:19]
        try:
            r["Details"] = json.loads(r["Details"]) if r["Details"] else None
        except ValueError:
            pass
        out.append(r)
        if len(out) >= limit:
            break
    return out


def read_file(db, engine, user, fid):
    rows = db.query("SELECT f.FileName AS name, f.MimeType AS mime, f.Data AS data, r.PNo AS pno FROM SA_Files f "
                    "JOIN SA_Requests r ON r.ID = f.RequestID WHERE f.ID = ?", (fid,))
    if not rows:
        return None
    emp = engine.ref()["employees"].get(int(rows[0]["pno"]))
    if not emp or not can_see(engine, user, emp):
        return None
    return rows[0]
