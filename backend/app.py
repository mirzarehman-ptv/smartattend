"""
SmartAttend API server.

    python app.py                 -> http://127.0.0.1:8765
"""
import json
import os
import secrets
import sys
import threading
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Flask, Response, abort, g, jsonify, request, send_from_directory, session

import writes as W
from assistant import ask
from db import (DATA_DIR, SA_TABLES, SCHEMA as S, Database, load_config, reference_names, save_config, schema_check,
                schema_text, writes_allowed)
from engine import Engine
from exports import pdf, xlsx
from insights import anomalies, device_status
import station_report as SR

VERSION = "1.0.0"
import sop as SOP

HERE = os.path.dirname(os.path.abspath(__file__))
FRONTEND = os.environ.get("SMARTATTEND_FRONTEND") or os.path.join(os.path.dirname(HERE), "frontend")
SQL_DIR = os.path.join(os.path.dirname(HERE), "sql")
if getattr(sys, "frozen", False):
    FRONTEND = os.path.join(sys._MEIPASS, "frontend")
    SQL_DIR = os.path.join(sys._MEIPASS, "sql")

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 26 * 1024 * 1024
cfg = load_config()
if not cfg.get("secret_key"):
    cfg["secret_key"] = secrets.token_hex(32)
    save_config(cfg)
app.secret_key = cfg["secret_key"]
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict", PERMANENT_SESSION_LIFETIME=timedelta(hours=10))

state = {}


def connect(c):
    state["db"] = Database(c)
    state["engine"] = Engine(state["db"], c)
    state["insights"] = {}
    threading.Thread(target=_warm, args=(state["engine"], c), daemon=True).start()


def _warm(eng, c):
    """Work out the last 35 days in the background so the first person to open SmartAttend doesn't wait."""
    try:
        d = eng.latest_date()
        eng.compute(d - timedelta(days=34), d, [])
        key = (d.isoformat(), None)
        state["insights"][key] = (datetime.now(), anomalies(eng, d, offline_hours=c.get("device_offline_hours", 24)))
    except Exception as ex:   # the database may not be reachable yet; pages will load it on demand
        print("Warm-up skipped:", ex)


connect(cfg)
db = lambda: state["db"]          # noqa: E731
engine = lambda: state["engine"]  # noqa: E731


# ------------------------------------------------------------------ local password store (used only if SA_Passwords is missing)
def _pw_path():
    os.makedirs(DATA_DIR, exist_ok=True)
    return os.path.join(DATA_DIR, "smartattend-passwords.json")


class LocalStore(dict):
    def __init__(self):
        try:
            with open(_pw_path(), encoding="utf-8") as f:
                super().__init__(json.load(f))
        except (OSError, ValueError):
            super().__init__()

    def __setitem__(self, k, v):
        super().__setitem__(k, v)
        with open(_pw_path(), "w", encoding="utf-8") as f:
            json.dump(dict(self), f)


# ------------------------------------------------------------------ auth
def current_user():
    if "user" not in g:
        g.user = W.load_user(db(), engine(), session["uid"]) if session.get("uid") else None
    return g.user


def login_required(fn):
    @wraps(fn)
    def wrap(*a, **kw):
        if not current_user():
            return jsonify({"error": "Sign in to continue."}), 401
        return fn(*a, **kw)
    return wrap


def need(perm):
    def deco(fn):
        @wraps(fn)
        @login_required
        def wrap(*a, **kw):
            if perm not in current_user()["perms"]:
                return jsonify({"error": "Your role does not allow this."}), 403
            return fn(*a, **kw)
        return wrap
    return deco


@app.errorhandler(W.WriteError)
def write_error(e):
    return jsonify({"error": str(e)}), 400


def scope():
    return current_user()["scope"]


def arg_center():
    sc = scope()
    if sc:
        return sc
    v = request.args.get("center")
    return int(v) if v and v.lstrip("-").isdigit() else None


def arg_date(name="date", default=None):
    v = request.args.get(name)
    if v:
        try:
            return datetime.strptime(v, "%Y-%m-%d").date()
        except ValueError:
            abort(400)
    return default or engine().latest_date()


def arg_month():
    v = request.args.get("month")
    ref = engine().latest_date()
    y, m = map(int, v.split("-")) if v else (ref.year, ref.month)
    first = date(y, m, 1)
    nxt = (first + timedelta(days=32)).replace(day=1)
    last = min(nxt - timedelta(days=1), ref)
    if last < first:
        last = nxt - timedelta(days=1)
    return first, last


def paging(rows):
    page = max(1, int(request.args.get("page") or 1))
    size = min(1000, max(10, int(request.args.get("size") or 200)))
    return {"total": len(rows), "page": page, "size": size, "rows": rows[(page - 1) * size: page * size]}


_FAILS = {}


@app.post("/api/login")
def login():
    import time
    ip, now = request.remote_addr or "?", time.time()
    fails = [t for t in _FAILS.get(ip, []) if now - t < 300]
    if len(fails) >= 5:
        return jsonify({"error": "Too many wrong passwords. Wait 5 minutes and try again."}), 429
    body = request.get_json(force=True)
    uid = W.check_login(db(), (body.get("username") or "").strip(), body.get("password") or "", LocalStore())
    if not uid:
        _FAILS[ip] = fails + [now]
        return jsonify({"error": "Username or password is incorrect, or the account is switched off."}), 401
    _FAILS.pop(ip, None)
    session.clear()
    session.permanent = True
    session["uid"] = uid
    g.pop("user", None)
    return jsonify(me_payload())


@app.post("/api/logout")
def logout():
    session.clear()
    return jsonify({"ok": True})


def me_payload():
    u = current_user()
    ref = engine().ref()
    return {"id": u["id"], "name": u["name"], "login": u["login"], "role": u["role"], "role_name": u["role_name"],
            "perms": u["perms"], "center": u["scope"],
            "center_name": ref["centers"].get(u["scope"]) or ("No station set - ask the admin" if u["scope"] == -1 else None),
            "station": u["station"], "mode": db().mode, "writes": writes_allowed(cfg) and db().has("SA_AuditLog")}


@app.get("/api/me")
@login_required
def me():
    return jsonify(me_payload())


@app.get("/api/meta")
@login_required
def meta():
    ref = engine().ref()
    sc = scope()
    centers = [{"id": k, "name": v} for k, v in sorted(ref["centers"].items(), key=lambda x: x[1]) if not sc or k == sc]
    depts = [{"id": d["id"], "name": d["path"], "station": d["station"], "station_name": ref["centers"].get(d["station"], ""),
              "root": d["id"] == d["station"]} for d in ref["depts"].values() if not sc or d["station"] == sc]
    depts.sort(key=lambda x: (x["station_name"], not x["root"], x["name"]))
    return jsonify({"centers": centers, "departments": depts, "latest_date": engine().latest_date().isoformat(),
                    "today": date.today().isoformat(), "timetables": list(ref["timetables"].values()),
                    "codes": sorted(ref["codes"].values(), key=lambda x: x["id"]), "quotas": ref["quotas"],
                    "center_rows": [{"id": k, "name": v} for k, v in ref["center_rows"].items()],
                    "employee_count": len(engine().filter_employees(center=sc)), "version": VERSION})


# ------------------------------------------------------------------ dashboard
@app.get("/api/dashboard")
@login_required
def dashboard():
    e = engine()
    d = arg_date()
    center = arg_center()
    emps = e.filter_employees(center=center)
    start = d - timedelta(days=29)
    today_rows = e.compute(d, d, emps)
    iso = d.isoformat()
    counts = {k: 0 for k in ("present", "late", "absent", "leave", "holiday", "off", "pending")}
    stations, late_list = {}, []
    for emp in emps:
        r = today_rows[emp["pno"]][iso]
        counts[r["status"]] += 1
        st = stations.setdefault(emp["center"], {"id": emp["center"], "name": emp["center_name"], "staff": 0, "present": 0, "late": 0,
                                                 "absent": 0, "leave": 0, "off": 0, "holiday": 0, "pending": 0})
        st["staff"] += 1
        st[r["status"]] += 1
        if r["status"] == "late":
            late_list.append({"pno": emp["pno"], "name": emp["name"], "center": emp["center_name"], "in": r["in"],
                              "late_min": r["late_min"], "shift_start": r["shift_start"]})
    for st in stations.values():
        exp = st["present"] + st["late"] + st["absent"] + st["leave"]
        st["expected"] = exp
        st["rate"] = round(100 * (st["present"] + st["late"]) / exp, 1) if exp else None
    devs = [d for d in device_status(e, cfg.get("device_offline_hours", 24))
            if center is None or (d["center"] in center if isinstance(center, (list, tuple, set)) else d["center"] == center)]
    for dv in devs:
        if dv["center"] in stations:
            stations[dv["center"]].setdefault("devices", []).append({"serial": dv["serial"], "status": dv["status"]})
    trend = []
    for k, c in sorted(e.day_status_counts(start, d, emps).items()):
        w = c["present"] + c["late"] + c["absent"] + c["leave"]
        att = c["present"] + c["late"]
        trend.append({"date": k, "expected": w, "present": c["present"], "late": c["late"], "absent": c["absent"], "leave": c["leave"],
                      "rate": round(100 * att / w, 1) if w else None, "late_rate": round(100 * c["late"] / att, 1) if att else None})
    ci = S["CheckInOut"]
    rec = db().query(f"SELECT {ci['pno']} AS pno, {ci['time']} AS t, {ci['serial']} AS sn, {ci['type']} AS ty FROM {ci['table']} "
                     f"WHERE {ci['time']} >= ? AND {ci['time']} < ? ORDER BY {ci['time']} DESC",
                     (db().dt(d), db().dt(datetime.combine(d + timedelta(days=1), datetime.min.time()) + timedelta(hours=6))))
    pset = {x["pno"] for x in emps}
    ref = e.ref()
    recent = []
    for r in rec:
        try:
            p = int(r["pno"])
        except (TypeError, ValueError):
            continue
        if p in pset:
            emp = ref["employees"][p]
            recent.append({"pno": p, "name": emp["name"], "center": emp["center_name"], "time": str(r["t"])[11:16],
                           "device": r["sn"], "manual": str(r["ty"]) == "10"})
        if len(recent) >= 9:
            break
    expected = counts["present"] + counts["late"] + counts["absent"] + counts["leave"]
    late_list.sort(key=lambda x: -x["late_min"])
    pending = 0
    if db().has("SA_Requests"):
        pending = sum(1 for x in W.list_requests(db(), e, current_user(), status="pending") if x["can_decide"])
    return jsonify({"date": iso, "counts": counts, "expected": expected, "staff": len(emps),
                    "rate": round(100 * (counts["present"] + counts["late"]) / expected, 1) if expected else None,
                    "stations": sorted(stations.values(), key=lambda x: x["name"]), "trend": trend, "recent": recent,
                    "late": late_list[:8], "pending_approvals": pending,
                    "devices": {"total": len(devs), "offline": sum(1 for x in devs if x["status"] == "offline")}})


@app.get("/api/insights")
@login_required
def insights_api():
    d, c = arg_date(), arg_center()
    key = (d.isoformat(), c)
    hit = state["insights"].get(key)
    if hit and (datetime.now() - hit[0]).total_seconds() < 600:
        return jsonify(hit[1])
    res = anomalies(engine(), d, center=c, offline_hours=cfg.get("device_offline_hours", 24))
    state["insights"][key] = (datetime.now(), res)
    return jsonify(res)


# ------------------------------------------------------------------ daily register
STATUS_LABEL = {"present": "Present", "late": "Late", "absent": "Not marked", "missing_out": "No punch-out", "issues": "Needs a look", "leave": "Leave", "holiday": "Holiday", "off": "Off", "pending": "Not yet"}
FLAG_LABEL = {"missing_out": "No punch-out", "early_out": "Left early", "overtime": "Overtime", "extra_day": "Worked on off day",
              "leave_but_present": "Leave + present", "half_day": "Half day", "on_duty": "On duty"}


def _hhmm(v):
    v = (v or "").strip()
    if len(v) >= 4 and ":" in v:
        h, m = v.split(":")[:2]
        if h.isdigit() and m.isdigit() and int(h) < 24 and int(m) < 60:
            return f"{int(h):02d}:{int(m):02d}"
    return None


def register_args():
    """Filters shared by the attendance search screen and its exports."""
    a = request.args
    d1 = arg_date()
    d2 = arg_date("to", d1) if a.get("to") else d1
    if d2 < d1:
        d1, d2 = d2, d1
    if (d2 - d1).days > 30:
        d2 = d1 + timedelta(days=30)
    return {"d1": d1, "d2": d2, "center": arg_center(), "dept": a.get("dept") or None, "status": a.get("status") or None,
            "q": a.get("q"), "after": _hhmm(a.get("after")), "before": _hhmm(a.get("before")),
            "manual": a.get("manual") == "1", "sort": a.get("sort") or "name",
            "shift": engine().ref()["timetables"].get(int(a["tt"]), {}).get("name") if (a.get("tt") or "").isdigit() else None,
            "late_by": int(a["late_by"]) if (a.get("late_by") or "").isdigit() else None,
            "early_by": int(a["early_by"]) if (a.get("early_by") or "").isdigit() else None}


def _mins(a, b):
    """minutes from clock time a to clock time b ('HH:MM'), allowing for shifts that cross midnight"""
    d = (int(b[:2]) * 60 + int(b[3:5])) - (int(a[:2]) * 60 + int(a[3:5]))
    if d < -720:
        d += 1440
    elif d > 720:
        d -= 1440
    return d


def register_rows(f):
    """One row per person per day, filtered. Counts are worked out before the status filter so the chips show totals."""
    e = engine()
    emps = e.filter_employees(center=f["center"], dept=f["dept"], q=f["q"])
    data = e.compute(f["d1"], f["d2"], emps)
    out, counts = [], {}
    st = f["status"]
    for emp in emps:
        for iso in sorted(data[emp["pno"]]):
            r = data[emp["pno"]][iso]
            if f["shift"] and r["shift"] != f["shift"]:
                continue
            r["late_by_min"] = _mins(r["shift_start"], r["in"]) if r["in"] and r["shift_start"] else None
            r["early_by_min"] = _mins(r["out"], r["shift_end"]) if r["out"] and r["shift_end"] else None
            if f["late_by"] is not None and not (r["late_by_min"] is not None and r["late_by_min"] >= f["late_by"]
                                                 and r["status"] in ("present", "late")):
                continue
            if f["early_by"] is not None and not (r["early_by_min"] is not None and r["early_by_min"] >= f["early_by"]
                                                  and r["status"] in ("present", "late")):
                continue
            if f["after"] and not (r["in"] and r["in"] > f["after"]):
                continue
            if f["before"] and not (r["out"] and r["out"] < f["before"]):
                continue
            if f["manual"] and not r["manual"]:
                continue
            counts[r["status"]] = counts.get(r["status"], 0) + 1
            if "missing_out" in r["flags"]:
                counts["missing_out"] = counts.get("missing_out", 0) + 1
            if r["flags"] or r["notes"]:
                counts["issues"] = counts.get("issues", 0) + 1
            counts["all"] = counts.get("all", 0) + 1
            if st == "issues" and not (r["flags"] or r["notes"]):
                continue
            if st == "missing_out" and "missing_out" not in r["flags"]:
                continue
            if st and st not in ("issues", "missing_out") and r["status"] != st:
                continue
            out.append({**{k: emp[k] for k in ("pno", "name", "title", "center_name", "dept_name")}, **r})
    srt = f["sort"]
    if srt == "in_desc":
        out.sort(key=lambda r: (r["in"] or ""), reverse=True)
    elif srt == "in_asc":
        out.sort(key=lambda r: (r["in"] or "99"))
    elif srt == "late":
        out.sort(key=lambda r: -(r.get("late_by_min") or -9999))
    elif srt == "early":
        out.sort(key=lambda r: -(r.get("early_by_min") or -9999))
    elif srt == "out_asc":
        out.sort(key=lambda r: (r["out"] or "99"))
    elif srt == "date":
        out.sort(key=lambda r: (r["date"], r["name"]))
    return out, counts


@app.get("/api/attendance")
@login_required
def attendance():
    f = register_args()
    rows, counts = register_rows(f)
    return jsonify({"date": f["d1"].isoformat(), "to": f["d2"].isoformat(), "counts": counts, **paging(rows)})


def _flags_text(r):
    parts = [FLAG_LABEL.get(f, f) for f in r["flags"] if f != "overtime"]
    if r.get("notes"):
        parts.append(r["notes"])
    return ", ".join(parts)


def _send(fmt, name, title, sub, cols, data, status_col=None, summary=None):
    if fmt == "xlsx":
        body, mime = xlsx(title, sub, cols, data, status_col), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "pdf":
        body, mime = pdf(title, sub, cols, data, status_col, summary), "application/pdf"
    else:
        abort(404)
    return Response(body, mimetype=mime, headers={"Content-Disposition": f'attachment; filename="{name}.{fmt}"'})


def _station_label():
    c = arg_center()
    return f"  |  {engine().ref()['centers'].get(c)}" if c else "  |  All stations"


@app.get("/api/export/attendance.<fmt>")
@login_required
def export_attendance(fmt):
    f = register_args()
    rows, _ = register_rows(f)
    rng = f["d1"] != f["d2"]
    cols = (["Date"] if rng else []) + ["PNo", "Name", "Designation", "Station", "Department", "Shift", "In", "Out", "Status",
                                        "Late by (min)", "Left early by (min)", "Overtime (min)", "Notes"]
    data = [([r["date"]] if rng else []) + [r["pno"], r["name"], r["title"], r["center_name"], r["dept_name"],
             f"{r['shift']} ({r['shift_start']}-{r['shift_end']})", r["in"] or "", r["out"] or "",
             STATUS_LABEL[r["status"]] + (f" ({r['leave_type']})" if r.get("leave_type") and r["status"] == "leave" else ""),
             r["late_by_min"] if (r.get("late_by_min") or 0) > 0 else "", r["early_by_min"] if (r.get("early_by_min") or 0) > 0 else "",
             r["ot_min"] or "", _flags_text(r)] for r in rows]
    when = f["d1"].strftime("%A, %d %B %Y") if not rng else f"{f['d1'].strftime('%d %b')} to {f['d2'].strftime('%d %b %Y')}"
    extra = "".join([f"  |  {f['shift']}" if f["shift"] else "",
                     f"  |  at least {f['late_by']} min after own shift start" if f["late_by"] is not None else "",
                     f"  |  left at least {f['early_by']} min before own shift end" if f["early_by"] is not None else "",
                     f"  |  came after {f['after']}" if f["after"] else "", f"  |  left before {f['before']}" if f["before"] else "",
                     f"  |  {STATUS_LABEL.get(f['status'], f['status'])}" if f["status"] else "", f"  |  search: {f['q']}" if f["q"] else ""])
    name = f"attendance-{f['d1'].isoformat()}" + (f"-to-{f['d2'].isoformat()}" if rng else "")
    return _send(fmt, name, "Attendance", when + _station_label() + extra, cols, data, status_col=9 if rng else 8)


# ------------------------------------------------------------------ monthly
SORTS = {"name": lambda x: x["name"], "rate": lambda x: x["attendance_rate"] if x["attendance_rate"] is not None else -1,
         "late": lambda x: x["late"], "absent": lambda x: x["absent"], "leave": lambda x: x["leave"], "ot": lambda x: x["ot_min"],
         "missing": lambda x: x["missing_out"], "worked": lambda x: x["worked_min"]}
STATUS_CODE = {"present": "p", "late": "l", "absent": "a", "leave": "v", "holiday": "h", "off": "o", "pending": "n"}


def monthly_rows(first, last, center, dept, q, compact=True):
    e = engine()
    emps = e.filter_employees(center=center, dept=dept, q=q)
    data = e.compute(first, last, emps)
    out = []
    for emp in emps:
        s = e.summarize(data[emp["pno"]])
        row = {**{k: emp[k] for k in ("pno", "name", "title", "center_name", "dept_name")}, **s}
        row["days"] = "".join(STATUS_CODE[data[emp["pno"]][k]["status"]] for k in sorted(data[emp["pno"]]))
        out.append(row)
    return out


@app.get("/api/monthly")
@login_required
def monthly():
    first, last = arg_month()
    rows = monthly_rows(first, last, arg_center(), request.args.get("dept") or None, request.args.get("q"))
    key = request.args.get("sort") or "name"
    rows.sort(key=SORTS.get(key, SORTS["name"]), reverse=request.args.get("dir") == "desc")
    tot = {k: sum(r[k] for r in rows) for k in ("present", "late", "absent", "leave", "working_days", "ot_min", "late_min")}
    return jsonify({"from": first.isoformat(), "to": last.isoformat(), "totals": tot, **paging(rows)})


def _h(m):
    return round(m / 60, 2)


@app.get("/api/export/monthly.<fmt>")
@login_required
def export_monthly(fmt):
    first, last = arg_month()
    rows = monthly_rows(first, last, arg_center(), request.args.get("dept") or None, request.args.get("q"))
    cols = ["PNo", "Name", "Designation", "Station", "Department", "Working days", "Present", "Late", "Absent", "Leave",
            "Attendance %", "Late (h)", "Overtime (h)", "No punch-out"]
    data = [[r["pno"], r["name"], r["title"], r["center_name"], r["dept_name"], r["working_days"], r["present"] + r["late"], r["late"],
             r["absent"], r["leave"], r["attendance_rate"] if r["attendance_rate"] is not None else "", _h(r["late_min"]),
             _h(r["ot_min"]), r["missing_out"]] for r in rows]
    sub = f"{first.strftime('%d %b')} to {last.strftime('%d %b %Y')}" + _station_label()
    return _send(fmt, f"monthly-{first.strftime('%Y-%m')}", "Monthly attendance summary", sub, cols, data)


# ------------------------------------------------------------------ station biometric report (HR sheet layout)
def _report_args():
    c = arg_center()
    if isinstance(c, (list, tuple, set)):
        c = sorted(c)[0] if len(c) == 1 or not request.args.get("center") else (int(request.args["center"]) if int(request.args["center"]) in c else None)
    if not c:
        return None
    d1, d2 = arg_date("from"), arg_date("to")
    if not d1 or not d2:
        last = engine().latest_date()
        d2 = d2 or last
        d1 = d1 or d2.replace(day=1)
    if d2 < d1:
        d1, d2 = d2, d1
    if (d2 - d1).days > 186:
        d1 = d2 - timedelta(days=186)
    dept = request.args.get("dept")
    return c, d1, d2, int(dept) if dept and dept.isdigit() else None


@app.get("/api/station-report")
@login_required
def station_report_api():
    a = _report_args()
    if not a:
        return jsonify({"error": "Choose a station first."}), 400
    rep = SR.build(engine(), db(), cfg, *a)
    for s in rep["sections"]:
        for r in s["rows"]:
            r["styles"] = SR.cell_styles(r, len(s["months"]))
    return jsonify({**rep, "categories": SR.CATEGORIES, "choices": SR.ROW_CHOICES,
                    "can_edit": "amend" in current_user()["perms"], "can_type": "employees" in current_user()["perms"]})


@app.get("/api/export/station-report.<fmt>")
@login_required
def station_report_export(fmt):
    a = _report_args()
    if not a:
        abort(400)
    rep = SR.build(engine(), db(), cfg, *a)
    name = f"{(rep['center_name'] or 'station').replace(' ', '_').upper()}_BIOMETRIC_DATA_{rep['from']}_to_{rep['to']}"
    if fmt == "xlsx":
        body, mime = SR.to_xlsx(rep), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif fmt == "pdf":
        body, mime = SR.to_pdf(rep), "application/pdf"
    else:
        abort(404)
    return Response(body, mimetype=mime, headers={"Content-Disposition": f'attachment; filename="{name}.{fmt}"'})


@app.post("/api/station-report/row")
@need("amend")
def station_report_row():
    j = request.get_json(force=True) or {}
    period, pno = str(j.get("period") or ""), j.get("pno")
    if period.count("|") != 2 or not str(pno).isdigit():
        return jsonify({"error": "Missing report or employee."}), 400
    cat = j.get("cat") if j.get("cat") in SR.ROW_CHOICES else "auto"
    remark = j.get("remark")
    remark = None if remark is None else str(remark).strip()[:200]
    val = None if cat == "auto" and remark is None else json.dumps({"cat": cat, "remark": remark})
    SR.Notes(db(), cfg).set("report", f"{period}|{int(pno)}", val, current_user()["name"])
    return jsonify({"ok": True})


@app.post("/api/employee-type")
@need("employees")
def employee_type():
    j = request.get_json(force=True) or {}
    pno, t = j.get("pno"), j.get("type")
    if not str(pno).isdigit() or t not in SR.EMP_TYPES:
        return jsonify({"error": "Choose regular, contractual or PBE."}), 400
    SR.Notes(db(), cfg).set("emptype", int(pno), None if t == "regular" else t, current_user()["name"])
    return jsonify({"ok": True})


# ------------------------------------------------------------------ SOP month-end leave deduction
def _sop_rows():
    first, last = arg_month()
    emps = engine().filter_employees(center=arg_center(), dept=request.args.get("dept") or None, q=request.args.get("q"))
    return SOP.calculate(engine(), cfg, emps, first, last)


@app.get("/api/sop")
@login_required
def sop_api():
    rows, d1, d2, rl = _sop_rows()
    key = request.args.get("sort") or "debit"
    sorts = {"debit": lambda r: (-r["leave_debit_total"], -r["net_short_min"]), "name": lambda r: r["name"].lower(),
             "short": lambda r: -r["net_short_min"], "absent": lambda r: -r["absent_sop"], "single": lambda r: -r["single_punch_days"]}
    rows.sort(key=sorts.get(key, sorts["debit"]))
    if request.args.get("only") == "1":
        rows = [r for r in rows if r["leave_debit_total"] or r["single_punch_days"] or r["net_short_min"]]
    tot = {k: sum(r[k] for r in rows) for k in ("el_deduct", "short_leaves_over", "single_punch_days", "absent_sop", "leave_debit_total")}
    return jsonify({"from": d1.isoformat(), "to": d2.isoformat(), "rules": rl, "totals": tot, **paging(rows)})


@app.get("/api/export/sop.<fmt>")
@login_required
def export_sop(fmt):
    rows, d1, d2, rl = _sop_rows()
    rows.sort(key=lambda r: (r["center_name"], r["dept_name"], r["name"]))
    cols = ["PNo", "Name", "Designation", "Station", "Department", "Staff", "Late days", "Late (h:mm)", "Left early days", "Early (h:mm)",
            "Short leaves", "Extra worked (h:mm)", "Net short (h:mm)", "Hours = 1 leave", "Earned leave to deduct", "Short leaves over 2 (days)",
            "Total leave to debit", "Carried short (h:mm)", "No check-out days", "Absent days (SOP)"]
    hm = lambda m: f"{m // 60}:{m % 60:02d}" if m else ""
    data = [[r["pno"], r["name"], r["title"], r["center_name"], r["dept_name"], r["staff_type"], r["late_days"] or "", hm(r["late_min"]),
             r["early_days"] or "", hm(r["early_min"]), r["short_leaves"] or "", hm(r["offset_min"]), hm(r["net_short_min"]), r["hours_per_leave"],
             r["el_deduct"] or "", r["short_leaves_over"] or "", r["leave_debit_total"] or "", hm(r["carry_min"]), r["single_punch_days"] or "",
             r["absent_sop"] or ""] for r in rows]
    sub = (f"{d1.strftime('%d %b')} to {d2.strftime('%d %b %Y')}{_station_label()}  |  SOP HPP/271/2171 (26.04.2019): late/early hours "
           f"totalled at month-end, {rl['hours_per_leave']} h = 1 earned leave ({rl['hours_per_leave_shift']} h for shift staff)"
           f"{', extra hours set against them' if rl['extra_offsets_short'] else ''}; {rl['short_leaves_free']} short leaves a month free, "
           f"each further one = 1 day; no check-in or check-out = absence")
    return _send(fmt, f"sop-leave-deduction-{d1.strftime('%Y-%m')}", "Leave deduction under the biometric SOP", sub, cols, data)


@app.get("/api/export/payroll.<fmt>")
@login_required
def export_payroll(fmt):
    """Overtime for payroll: time worked beyond each day's shift length (all of it on off days and holidays)."""
    first, last = arg_month()
    rows = monthly_rows(first, last, arg_center(), request.args.get("dept") or None, request.args.get("q"))
    leave_types = sorted({k for r in rows for k in r["leave_by_type"]})
    cols = ["PNo", "Name", "Designation", "Station", "Department", "Working days", "Present", "Absent", *leave_types,
            "Late days", "Late (h)", "Worked (h)", "Overtime (h)", "On double-pay holidays (h)", "Payable overtime (h)"]
    data = [[r["pno"], r["name"], r["title"], r["center_name"], r["dept_name"], r["working_days"], r["present"] + r["late"], r["absent"],
             *[r["leave_by_type"].get(t, 0) for t in leave_types], r["late"], _h(r["late_min"]), _h(r["worked_min"]), _h(r["ot_min"]),
             _h(r["ot_double_min"]), _h(r["ot_min"] + r["ot_double_min"])] for r in rows]
    otc = cfg.get("overtime") or {}
    sub = (f"{first.strftime('%B %Y')}{_station_label()}  |  Overtime = time worked beyond the shift's hours, counted from "
           f"{otc.get('threshold_min', 30)} minutes" + (f", rounded down to {otc['round_to_min']} minutes" if otc.get("round_to_min") else "")
           + ". Double-pay holiday hours count twice in the payable column.")
    return _send(fmt, f"payroll-overtime-{first.strftime('%Y-%m')}", "Overtime for payroll", sub, cols, data)


# ------------------------------------------------------------------ employees
@app.get("/api/employees")
@login_required
def employees():
    e = engine()
    emps = e.filter_employees(center=arg_center(), dept=request.args.get("dept") or None, q=request.args.get("q"))
    d = e.latest_date()
    page = paging(emps)
    data = e.compute(d - timedelta(days=29), d, page["rows"])
    out = []
    for emp in page["rows"]:
        s = e.summarize(data[emp["pno"]])
        out.append({**{k: emp[k] for k in ("pno", "name", "title", "center_name", "dept_name", "dept", "tt")},
                    "shift": e.ref()["timetables"].get(emp["tt"], {}).get("name", "-"),
                    "rate_30d": s["attendance_rate"], "late_30d": s["late"], "today": data[emp["pno"]][d.isoformat()]["status"]})
    page["rows"] = out
    return jsonify({**page, "as_of": d.isoformat()})


@app.get("/api/search")
@login_required
def search():
    """Quick search by name or personal number, with each person's attendance on the chosen date."""
    e = engine()
    q = (request.args.get("q") or "").strip()
    if len(q) < 1:
        return jsonify({"rows": [], "date": None, "total": 0})
    d = arg_date()
    emps = e.filter_employees(center=scope(), q=q)
    ql = q.lower()

    def rank(x):
        p = str(x["pno"])
        return (0 if p == q else 1 if p.startswith(q) else 2 if x["name"].lower().startswith(ql) else
                3 if any(w.startswith(ql) for w in x["name"].lower().split()) else 4, x["name"])
    emps.sort(key=rank)
    top = emps[:8]
    rows = e.compute(d, d, top)
    out = []
    for x in top:
        r = rows[x["pno"]][d.isoformat()]
        out.append({**{k: x[k] for k in ("pno", "name", "title", "center_name", "dept_name")},
                    **{k: r[k] for k in ("status", "in", "out", "late_min", "ot_min", "leave_type", "shift_start", "shift_end", "holiday")}})
    return jsonify({"rows": out, "date": d.isoformat(), "total": len(emps)})


@app.get("/api/employee/<int:pno>")
@login_required
def employee(pno):
    e = engine()
    emp = e.ref()["employees"].get(pno)
    if not emp or not W.can_see(e, current_user(), emp):
        return jsonify({"error": "Employee not found."}), 404
    first, last = arg_month()
    days = e.compute(first, last, [emp])[pno]
    s = e.summarize(days)
    ref_d = e.latest_date()
    hist = e.compute(max(ref_d - timedelta(days=89), e.first_date()), ref_d, [emp])[pno]
    arrivals = sorted(int(r["in"][:2]) * 60 + int(r["in"][3:]) for r in hist.values() if r["in"] and r["status"] in ("present", "late"))
    typical = f"{arrivals[len(arrivals)//2]//60:02d}:{arrivals[len(arrivals)//2]%60:02d}" if arrivals else None
    wl, wn = [0] * 7, [0] * 7
    for r in hist.values():
        if r["status"] in ("present", "late"):
            wd = datetime.strptime(r["date"], "%Y-%m-%d").weekday()
            wn[wd] += 1
            wl[wd] += r["status"] == "late"
    used = e.leave_used(first.year, {pno}).get(pno, {})
    codes = e.ref()["codes"]
    balances = [{"code": c, "name": codes[c]["name"], "used": used.get(c, 0), "quota": e.ref()["quotas"].get(c)}
                for c in sorted(codes) if codes[c]["behaviour"] == "leave"]
    reqs = W.list_requests(db(), e, current_user(), pno=pno, limit=30) if db().has("SA_Requests") else []
    return jsonify({"employee": {k: emp[k] for k in ("pno", "name", "title", "center_name", "dept_name", "dept", "tt", "center")},
                    "shift": e.shift_for(emp, last), "default_shift": emp["tt"], "from": first.isoformat(), "to": last.isoformat(),
                    "days": list(days.values()), "summary": s, "typical_arrival": typical, "summary_90d": e.summarize(hist),
                    "weekday_late": [round(100 * l / n) if n else None for l, n in zip(wl, wn)], "balances": balances,
                    "year": first.year, "requests": reqs})


@app.get("/api/export/employee/<int:pno>.<fmt>")
@login_required
def export_employee(pno, fmt):
    e = engine()
    emp = e.ref()["employees"].get(pno)
    if not emp or not W.can_see(e, current_user(), emp):
        abort(404)
    first, last = arg_month()
    days = e.compute(first, last, [emp])[pno]
    s = e.summarize(days)
    cols = ["Date", "Day", "Shift", "Status", "In", "Out", "Worked", "Late (min)", "Overtime (min)", "Notes"]
    data = []
    for r in days.values():
        dd = datetime.strptime(r["date"], "%Y-%m-%d")
        data.append([dd.strftime("%d %b"), dd.strftime("%a"), f"{r['shift_start']}-{r['shift_end']}",
                     STATUS_LABEL[r["status"]] + (f" ({r['leave_type']})" if r.get("leave_type") and r["status"] == "leave" else ""),
                     r["in"] or "", r["out"] or "", f"{r['worked_min']//60}:{r['worked_min']%60:02d}" if r["worked_min"] else "",
                     r["late_min"] or "", r["ot_min"] or "", r.get("holiday") or _flags_text(r)])
    summary = {"Present": s["present"] + s["late"], "Late": s["late"], "Absent": s["absent"], "Leave": s["leave"],
               "Attendance": f"{s['attendance_rate']}%" if s["attendance_rate"] is not None else "-",
               "Overtime": f"{s['ot_min']//60}h {s['ot_min']%60}m"}
    return _send(fmt, f"attendance-{pno}-{first.strftime('%Y-%m')}", f"{emp['name']} ({emp['pno']})",
                 f"{emp['title']}, {emp['dept_name']}, {emp['center_name']}  |  {first.strftime('%B %Y')}", cols, data, status_col=3, summary=summary)


@app.post("/api/employees")
@need("employees")
def add_employee():
    return jsonify(W.save_employee(db(), engine(), cfg, current_user(), request.get_json(force=True), new=True))


@app.put("/api/employees/<int:pno>")
@need("employees")
def edit_employee(pno):
    body = request.get_json(force=True)
    body["pno"] = pno
    return jsonify(W.save_employee(db(), engine(), cfg, current_user(), body))


@app.post("/api/transfer")
@need("employees")
def transfer():
    return jsonify(W.transfer(db(), engine(), cfg, current_user(), request.get_json(force=True)))


# ------------------------------------------------------------------ amendments
@app.get("/api/requests")
@login_required
def requests_list():
    if not db().has("SA_Requests"):
        return jsonify({"rows": [], "ready": False})
    rows = W.list_requests(db(), engine(), current_user(), status=request.args.get("status") or None, pno=request.args.get("pno"))
    return jsonify({"rows": rows, "ready": True})


@app.post("/api/requests")
@login_required
def requests_create():
    data = {k: v for k, v in request.form.items()}
    data["apply_now"] = data.get("apply_now") in ("1", "true", "on")
    files = [{"name": f.filename or "file", "mime": f.mimetype or "application/octet-stream", "data": f.read()}
             for f in request.files.getlist("files") if f and f.filename]
    return jsonify(W.create_request(db(), engine(), cfg, current_user(), data, files))


@app.post("/api/requests/<int:rid>/decide")
@need("approve")
def requests_decide(rid):
    body = request.get_json(force=True)
    return jsonify(W.decide(db(), engine(), cfg, current_user(), rid, bool(body.get("approve")), body.get("note")))


@app.post("/api/requests/<int:rid>/undo")
@need("amend")
def requests_undo(rid):
    return jsonify(W.undo(db(), engine(), cfg, current_user(), rid))


@app.get("/api/files/<int:fid>")
@login_required
def file_get(fid):
    f = W.read_file(db(), engine(), current_user(), fid)
    if not f:
        abort(404)
    safe = "".join(ch for ch in f["name"] if ch.isalnum() or ch in "._- ") or "file"
    return Response(f["data"], mimetype=f["mime"] or "application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{safe}"', "X-Content-Type-Options": "nosniff"})


# ------------------------------------------------------------------ leave balances
@app.get("/api/leave-balances")
@login_required
def leave_balances():
    e = engine()
    year = int(request.args.get("year") or e.latest_date().year)
    emps = e.filter_employees(center=arg_center(), dept=request.args.get("dept") or None, q=request.args.get("q"))
    used = e.leave_used(year, {x["pno"] for x in emps})
    codes = [c for c in sorted(e.ref()["codes"].values(), key=lambda x: x["id"]) if c["behaviour"] == "leave"]
    rows = [{"pno": x["pno"], "name": x["name"], "title": x["title"], "center_name": x["center_name"], "dept_name": x["dept_name"],
             "used": {str(c["id"]): used.get(x["pno"], {}).get(c["id"], 0) for c in codes}} for x in emps]
    key = request.args.get("sort")
    if key and key.isdigit():
        rows.sort(key=lambda r: -r["used"].get(key, 0))
    return jsonify({"year": year, "codes": codes, "quotas": {str(k): v for k, v in e.ref()["quotas"].items()}, **paging(rows)})


# ------------------------------------------------------------------ holidays
@app.get("/api/holidays")
@login_required
def holidays():
    year = int(request.args.get("year") or date.today().year)
    ref = engine().ref()
    rows = [h for h in ref["holiday_list"] if h["date"].startswith(str(year))]
    for h in rows:
        h["station_names"] = [ref["centers"].get(s, str(s)) for s in h["stations"]]
    return jsonify({"year": year, "rows": rows})


@app.post("/api/holidays")
@need("holidays")
def holidays_save():
    return jsonify(W.save_holiday(db(), engine(), cfg, current_user(), request.get_json(force=True)))


@app.delete("/api/holidays/<int:hid>")
@need("holidays")
def holidays_delete(hid):
    return jsonify(W.delete_holiday(db(), engine(), cfg, current_user(), hid))


# ------------------------------------------------------------------ shifts and roster
@app.get("/api/timetables")
@login_required
def timetables():
    ref = engine().ref()
    counts = {}
    for emp in ref["employees"].values():
        counts[emp["tt"]] = counts.get(emp["tt"], 0) + 1
    return jsonify([{**t, "employees": counts.get(t["id"], 0)} for t in ref["timetables"].values()])


@app.post("/api/timetables")
@need("shifts")
def timetables_save():
    return jsonify(W.save_timetable(db(), engine(), cfg, current_user(), request.get_json(force=True)))


@app.get("/api/roster")
@login_required
def roster():
    e = engine()
    first, last = arg_month()
    nxt = (first + timedelta(days=32)).replace(day=1)
    dept = request.args.get("dept")
    if not dept:
        return jsonify({"rows": [], "month": first.strftime("%Y-%m")})
    emps = e.filter_employees(center=scope(), dept=int(dept))
    _, _, us, ds = e._load_range(first, nxt - timedelta(days=1))
    ref = e.ref()
    rows = []
    for emp in emps:
        segs = us.get((emp["pno"], first.year, first.month), [])
        rows.append({"pno": emp["pno"], "name": emp["name"], "title": emp["title"], "dept_name": emp["dept_name"],
                     "default": emp["tt"], "default_name": ref["timetables"].get(emp["tt"], {}).get("name", "-"),
                     "month_tt": segs[0][2] if segs else None, "segments": len(segs),
                     "effective": e.shift_for(emp, first, us, ds)["name"]})
    return jsonify({"month": first.strftime("%Y-%m"), "dept_tt": ds.get((int(dept), first.year, first.month)), "rows": rows})


@app.post("/api/roster")
@need("shifts")
def roster_save():
    return jsonify(W.set_roster(db(), engine(), cfg, current_user(), request.get_json(force=True)))


# ------------------------------------------------------------------ users, roles, notifications, audit
@app.get("/api/users")
@need("users")
def users():
    rows, roles = W.list_users(db(), engine())
    ch = S["Channels"]
    try:
        channels = db().query(f"SELECT {ch['id']} AS id, {ch['name']} AS name FROM {ch['table']}")
    except Exception:
        channels = []
    allr = {r["id"]: r for r in W.roles_with_perms(db())}
    return jsonify({"rows": rows, "roles": [{"id": k, "name": v, "all": "view_all" in (allr.get(k, {}).get("perms") or [])} for k, v in roles.items()],
                    "channels": channels})


@app.post("/api/users")
@need("users")
def users_save():
    return jsonify(W.save_user(db(), engine(), cfg, current_user(), request.get_json(force=True), LocalStore()))


@app.get("/api/roles")
@need("users")
def roles():
    return jsonify({"roles": W.roles_with_perms(db()), "permissions": W.PERMISSIONS})


@app.post("/api/roles")
@need("users")
def roles_save():
    return jsonify(W.save_role(db(), engine(), cfg, current_user(), request.get_json(force=True)))


@app.get("/api/notifications")
@login_required
def notifications():
    return jsonify(W.my_notifications(db(), current_user()))


@app.post("/api/notifications/<nid>/read")
@login_required
def notifications_read(nid):
    W.ack_notification(db(), current_user(), nid if nid == "all" else int(nid))
    return jsonify({"ok": True})


@app.get("/api/audit")
@need("audit")
def audit():
    if not db().has("SA_AuditLog"):
        return jsonify({"rows": [], "ready": False})
    a = request.args
    return jsonify({"rows": W.audit_log(db(), a.get("q"), a.get("user"), a.get("entity"), a.get("from"), a.get("to")), "ready": True})


# ------------------------------------------------------------------ devices & assistant
@app.get("/api/devices")
@login_required
def devices():
    sc = scope()
    return jsonify([d for d in device_status(engine(), cfg.get("device_offline_hours", 24)) if not sc or d["center"] == sc])


@app.post("/api/ask")
@login_required
def ask_api():
    q = (request.get_json(force=True).get("question") or "").strip()[:500]
    if not q:
        return jsonify({"error": "Type a question first."}), 400
    return jsonify(ask(q, engine(), cfg, scope()))


# ------------------------------------------------------------------ phones on the office network
LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = 8765


def lan_addresses():
    """this PC's addresses on the office network (no traffic is sent)"""
    import socket
    found = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("192.168.27.31", 1433))   # picks the network card that reaches the database server
        found.append(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass
    return [a for i, a in enumerate(found) if a not in found[:i] and not a.startswith("127.") and not a.startswith("169.254.")]


def _phone_info(c):
    on = bool(c.get("phone_access"))
    live = LISTEN_HOST == "0.0.0.0"
    return {"enabled": on, "live": live, "restart_needed": on != live, "port": LISTEN_PORT,
            "urls": [f"http://{a}:{LISTEN_PORT}" for a in lan_addresses()] if live else []}


# ------------------------------------------------------------------ settings
def _public_cfg():
    c = load_config()
    return {"mode": c["mode"], "device_offline_hours": c.get("device_offline_hours", 24),
            "sqlserver": {**c["sqlserver"], "password": "********" if c["sqlserver"].get("password") else ""},
            "ai": {"model": c["ai"].get("model"), "has_key": bool(c["ai"].get("anthropic_api_key"))},
            "allow_writes": writes_allowed(c), "overtime": c.get("overtime"), "leave_quota": c.get("leave_quota") or {},
            "code_behaviour": c.get("code_behaviour") or {}, "offday_convention": c.get("offday_convention", "sun1"),
            "sop": SOP.rules(c), "phone": _phone_info(c),
            "sa_tables": {t: db().has(t) for t in SA_TABLES} if c["mode"] == db().mode else None}


@app.get("/api/settings")
@need("settings")
def get_settings():
    return jsonify(_public_cfg())


def _merge(body):
    c = load_config()
    if "phone_access" in body:
        c["phone_access"] = bool(body["phone_access"])
    if "mode" in body:
        c["mode"] = "sqlserver" if body["mode"] == "sqlserver" else "demo"
    ss = body.get("sqlserver") or {}
    for k in ("server", "database", "user", "driver"):
        if k in ss:
            c["sqlserver"][k] = str(ss[k]).strip()
    if "trusted" in ss:
        c["sqlserver"]["trusted"] = bool(ss["trusted"])
    if ss.get("password") and ss["password"] != "********":
        c["sqlserver"]["password"] = ss["password"]
    ai = body.get("ai") or {}
    if ai.get("anthropic_api_key"):
        c["ai"]["anthropic_api_key"] = ai["anthropic_api_key"].strip()
    if ai.get("model"):
        c["ai"]["model"] = ai["model"].strip()
    if body.get("device_offline_hours"):
        c["device_offline_hours"] = max(1, int(body["device_offline_hours"]))
    if "allow_writes" in body:
        c["allow_writes"] = bool(body["allow_writes"])
    if isinstance(body.get("overtime"), dict):
        c["overtime"] = {"threshold_min": max(0, int(body["overtime"].get("threshold_min") or 0)),
                         "round_to_min": max(0, int(body["overtime"].get("round_to_min") or 0))}
    if isinstance(body.get("leave_quota"), dict):
        c["leave_quota"] = {k: int(v) for k, v in body["leave_quota"].items() if str(v).strip().isdigit()}
    if isinstance(body.get("sop"), dict):
        cur, b = SOP.rules(c), body["sop"]
        for k in ("hours_per_leave", "hours_per_leave_shift", "short_leaves_free", "short_leave_minutes", "request_within_days"):
            if str(b.get(k, "")).strip().isdigit():
                cur[k] = max(0, min(int(b[k]), 600))
        for k in ("single_punch_is_absent", "extra_offsets_short"):
            if k in b:
                cur[k] = bool(b[k])
        c["sop"] = cur
    if isinstance(body.get("code_behaviour"), dict):
        c["code_behaviour"] = {k: v for k, v in body["code_behaviour"].items()
                               if v in ("leave", "absent", "off", "overtime", "halfday", "duty", "times", "short_leave")}
    if body.get("offday_convention") in ("sun1", "mon0"):
        c["offday_convention"] = body["offday_convention"]
    return c


@app.post("/api/settings/test")
@need("settings")
def test_settings():
    c = _merge(request.get_json(force=True))
    try:
        d = Database(c)
        d.test()
        n = d.query(f"SELECT COUNT(*) AS n FROM {S['Employe']['table']}")[0]["n"]
        return jsonify({"ok": True, "message": f"Connected. {n} employees found."})
    except ModuleNotFoundError:
        return jsonify({"ok": False, "message": "The SQL Server driver for Python is missing. Close SmartAttend and run Start SmartAttend again."})
    except RuntimeError as ex:
        return jsonify({"ok": False, "message": str(ex)})
    except Exception as ex:
        return jsonify({"ok": False, "message": f"Could not connect: {ex}"})


@app.post("/api/settings/schema")
@need("settings")
def check_schema():
    c = _merge(request.get_json(force=True))
    try:
        d = Database(c)
        report, real, sa = schema_check(d)
        refs = reference_names(d)
    except ModuleNotFoundError:
        return jsonify({"ok": False, "message": "The SQL Server driver for Python is missing."})
    except Exception as ex:
        return jsonify({"ok": False, "message": f"Could not read the database structure: {ex}"})
    missing = sum(1 for r in report for x in r["columns"] if not x["found"] and x.get("note") == "required") + \
        sum(1 for r in report if not r["found"] and r["note"] == "required")
    return jsonify({"ok": True, "report": report, "tables": len(real), "missing": missing, "sa": sa,
                    "text": schema_text(real, report, sa, refs)})


@app.post("/api/settings/create-tables")
@need("settings")
def create_tables():
    c = _merge(request.get_json(force=True))
    d = Database(c)
    if not d.sqlserver:
        return jsonify({"ok": True, "message": "The demo database already has them."})
    with open(os.path.join(SQL_DIR, "smartattend-tables.sql"), encoding="utf-8") as f:
        script = f.read()
    stmts = [s.strip() for s in script.split("IF OBJECT_ID") if s.strip() and not s.strip().startswith("--")]
    try:
        with d.tx() as cur:
            for s in stmts:
                cur.execute("IF OBJECT_ID" + s)
        return jsonify({"ok": True, "message": "SmartAttend tables are ready."})
    except Exception as ex:
        return jsonify({"ok": False, "message": f"Could not create the tables ({ex}). Ask IT to run sql/smartattend-tables.sql on the server."})


@app.post("/api/settings")
@need("settings")
def save_settings():
    global cfg
    c = _merge(request.get_json(force=True))
    save_config(c)
    cfg = c
    connect(c)
    return jsonify(_public_cfg())


@app.post("/api/password")
@login_required
def change_password():
    W.change_own_password(db(), cfg, current_user(), request.get_json(force=True).get("new_password", ""), LocalStore())
    return jsonify({"ok": True})


# ------------------------------------------------------------------ frontend
@app.get("/")
def index():
    return send_from_directory(FRONTEND, "index.html")


@app.get("/<path:p>")
def static_files(p):
    if p.startswith("api/"):
        abort(404)
    if p.endswith(".webmanifest"):
        return send_from_directory(FRONTEND, p, mimetype="application/manifest+json")
    return send_from_directory(FRONTEND, p)


def serve(port):
    global LISTEN_HOST, LISTEN_PORT
    # phones (iPhone) on the office network can open SmartAttend when Settings > Phones is switched on
    host = os.environ.get("SMARTATTEND_HOST") or ("0.0.0.0" if load_config().get("phone_access") else "127.0.0.1")
    LISTEN_HOST, LISTEN_PORT = host, port
    try:
        from waitress import serve as wserve      # production server, handles many users at once
        print("Using waitress")
        wserve(app, host=host, port=port, threads=12)
    except ImportError:
        app.run(host=host, port=port, threaded=True)


if __name__ == "__main__":
    port = int(os.environ.get("SMARTATTEND_PORT", "8765"))
    print(f"SmartAttend running on http://127.0.0.1:{port}")
    if os.environ.get("SMARTATTEND_OPEN_BROWSER") == "1":
        import threading
        import webbrowser
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()
    serve(port)
