"""
Attendance engine: turns punches, shifts, rosters and day codes into a daily status.

Station   = top-level department (Departments.ParentID = 0). Centers are matched to stations by name.
Shift     = UserShifts (monthly roster) > DepartmentShifts (department, month) > Employe.TimeTableID > Departments.TimeTableID
Day codes = ShiftOverwrite rows; their meaning comes from the Leaves table name (or Settings):
            leave | absent | off | overtime | halfday | duty | times
Overtime  = worked time minus the shift's length (what payroll uses). On an off day or holiday all worked time counts.

Status: present, late, absent, leave, holiday, off, pending
Flags:  missing_out, early_out, overtime, extra_day, leave_but_present, half_day, on_duty
"""
import re
import threading
import time
from collections import OrderedDict, defaultdict
from datetime import date, datetime, timedelta

from db import SCHEMA as S, normalize_time

DT = "%Y-%m-%d %H:%M:%S"
FIELDS = ("date", "status", "in", "out", "late_min", "ot_min", "ot_double", "worked_min", "flags", "device",
          "shift", "shift_start", "shift_end", "manual", "leave_type", "code", "holiday", "notes", "early_min")
CACHE_DAYS = 70
FRESH_SECONDS = 60


def _d(s):
    return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()


def _norm_name(s):
    return re.sub(r"[^a-z0-9]", "", str(s).lower().replace("ptv", "").replace("pakistan", "").replace("television", "").replace("tv", ""))


def behaviour_from_name(name):
    n = str(name or "").lower()
    if "absent" in n:
        return "absent"
    if "overtime" in n or "over time" in n:
        return "overtime"
    if "ignore" in n or "weekly off" in n or "week off" in n or "rest" in n or n.strip() in ("off", "off day"):
        return "off"
    if "half" in n:
        return "halfday"
    if "short" in n:
        return "short_leave"
    if "late" in n or "early" in n or "check" in n:
        return "times"
    if "duty" in n or "tour" in n:
        return "duty"
    return "leave"


class Engine:
    def __init__(self, db, cfg=None):
        self.db = db
        self.cfg = cfg or {}
        self._ref = None
        self._ref_at = 0
        self._days = OrderedDict()     # iso -> (computed_at, {pno: tuple})
        self._lock = threading.RLock()

    # ------------------------------------------------------------ cache control
    def invalidate(self, dates=None, ref=False):
        with self._lock:
            if ref:
                self._ref = None
            if dates is None:
                self._days.clear()
            else:
                for d in dates:
                    self._days.pop(d.isoformat() if isinstance(d, date) else str(d)[:10], None)

    # ------------------------------------------------------------ reference data
    def ref(self):
        with self._lock:
            if self._ref and time.time() - self._ref_at < 300:
                return self._ref
            self._ref = self._load_ref()
            self._ref_at = time.time()
            self._days.clear()
            return self._ref

    def _load_ref(self):
        q, db = self.db.query, self.db
        c, d, t, e, lv = S["Centers"], S["Departments"], S["TimeTable"], S["Employe"], S["Leaves"]
        centers = {r["id"]: r["name"] for r in q(f"SELECT {c['id']} AS id, {c['name']} AS name FROM {c['table']}")}
        depts = {}
        for r in q(f"SELECT {d['id']} AS id, {d['name']} AS name, {d['parent']} AS parent, {d['tt']} AS tt FROM {d['table']}"):
            depts[r["id"]] = r

        def root(did):
            seen = set()
            while did in depts and depts[did]["parent"] not in (0, None, did) and did not in seen:
                seen.add(did)
                did = depts[did]["parent"]
            return did

        for dd in depts.values():
            dd["station"] = root(dd["id"])
            path, cur, seen = [], dd["id"], set()
            while cur in depts and cur != dd["station"] and cur not in seen:
                seen.add(cur)
                path.append(depts[cur]["name"])
                cur = depts[cur]["parent"]
            dd["path"] = " / ".join(reversed(path)) or depts.get(dd["station"], {}).get("name", "-")
        stations = {sid: depts[sid]["name"] for sid in {dd["station"] for dd in depts.values()} if sid in depts}
        # match Centers (used by Users and GazettedLeaves) to stations
        c2s = {}
        by_norm = {_norm_name(n): sid for sid, n in stations.items()}
        for cid, cname in centers.items():
            nn = _norm_name(cname)
            sid = by_norm.get(nn) or next((s for k, s in by_norm.items() if k and nn and (k in nn or nn in k)), None)
            if sid is None and cid in stations:
                sid = cid
            if sid is not None:
                c2s[cid] = sid
        s2c = {}
        for cid, sid in c2s.items():
            s2c.setdefault(sid, cid)

        # shifts
        conv = self.cfg.get("offday_convention", "sun1")

        def wd(v):
            try:
                v = int(v)
            except (TypeError, ValueError):
                return None
            if conv == "mon0":
                return v if 0 <= v <= 6 else None
            return (v + 5) % 7 if 1 <= v <= 7 else None     # 1=Sunday -> 6, 2=Monday -> 0

        cols = [f"{t[k]} AS {k}" for k in ("id", "name", "start", "end", "hd_start", "hd_end", "halfday", "off1", "off2", "late", "early")]
        try:
            tts = q(f"SELECT {', '.join(cols)} FROM {t['table']}")
        except Exception:
            tts = q(f"SELECT {t['id']} AS id, {t['name']} AS name, {t['start']} AS start, {t['end']} AS end FROM {t['table']}")
        timetables = {}
        for r in tts:
            offs = {x for x in (wd(r.get("off1")), wd(r.get("off2"))) if x is not None}
            if "off1" not in r:
                offs = {5, 6}
            timetables[r["id"]] = {"id": r["id"], "name": r["name"], "start": normalize_time(r["start"]) or "09:00",
                                   "end": normalize_time(r["end"]) or "17:00", "late": int(r.get("late") or 15),
                                   "early": int(r.get("early") or 15), "offdays": sorted(offs),
                                   "halfday": wd(r.get("halfday")), "hd_start": normalize_time(r.get("hd_start")),
                                   "hd_end": normalize_time(r.get("hd_end")),
                                   "off1": r.get("off1"), "off2": r.get("off2"), "halfday_raw": r.get("halfday")}
        # day codes
        codes = {}
        overrides = self.cfg.get("code_behaviour") or {}
        try:
            for r in q(f"SELECT {lv['id']} AS id, {lv['name']} AS name FROM {lv['table']}"):
                b = overrides.get(str(r["id"])) or behaviour_from_name(r["name"])
                codes[int(r["id"])] = {"id": int(r["id"]), "name": r["name"], "behaviour": b, "auto": str(r["id"]) not in overrides}
        except Exception:
            pass
        quotas = {}
        for cid, cd in codes.items():
            qv = (self.cfg.get("leave_quota") or {}).get(str(cid))
            if qv is None and "casual" in cd["name"].lower():
                qv = 21
            if qv is not None and qv != "":
                quotas[cid] = int(qv)
        emps = {}
        for r in q(f"SELECT {e['pno']} AS pno, {e['name']} AS name, {e['title']} AS title, {e['dept']} AS dept, {e['tt']} AS tt FROM {e['table']}"):
            try:
                r["pno"] = int(r["pno"])
            except (TypeError, ValueError):
                continue
            dep = depts.get(r["dept"]) or {}
            r["center"] = dep.get("station")
            r["center_name"] = stations.get(dep.get("station"), "-")
            r["dept_name"] = dep.get("path", "-")
            emps[r["pno"]] = r
        holidays = defaultdict(dict)
        g = S["GazettedLeaves"]
        try:
            rows = q(f"SELECT {g['id']} AS id, {g['date']} AS d, {g['name']} AS n, {g['double']} AS dbl, {g['centers']} AS c FROM {g['table']}")
        except Exception:
            rows = []
        hol_list = []
        for r in rows:
            iso = str(r["d"])[:10]
            ids = [p.strip() for p in str(r["c"] if r["c"] is not None else "0").replace(";", ",").split(",") if p.strip()]
            allc = not ids or "0" in ids or any(p.upper() == "ALL" for p in ids)
            st = [] if allc else [c2s.get(int(p), int(p)) for p in ids if p.isdigit()]
            info = (r["n"], bool(r["dbl"]))
            if allc:
                holidays[iso]["ALL"] = info
            for s in st:
                holidays[iso][s] = info
            hol_list.append({"id": r["id"], "date": iso, "name": r["n"], "double": bool(r["dbl"]), "all": allc,
                             "centers": [int(p) for p in ids if p.isdigit() and p != "0"], "stations": st})
        return {"centers": stations, "center_rows": centers, "c2s": c2s, "s2c": s2c, "depts": depts,
                "timetables": timetables, "codes": codes, "quotas": quotas, "employees": emps,
                "holidays": holidays, "holiday_list": sorted(hol_list, key=lambda x: x["date"])}

    def filter_employees(self, center=None, dept=None, q=None, pnos=None):
        cset = None
        if isinstance(center, (list, tuple, set)):
            cset = {int(c) for c in center}
        elif center:
            cset = {int(center)}
        dset = None
        if dept:
            dept = int(dept)
            depts = self.ref()["depts"]
            dset = {i for i in depts if self._under(i, dept, depts)}
        ql = (q or "").strip().lower()
        out = []
        for e in self.ref()["employees"].values():
            if cset is not None and e["center"] not in cset:
                continue
            if dset is not None and e["dept"] not in dset:
                continue
            if pnos is not None and e["pno"] not in pnos:
                continue
            if ql and ql not in e["name"].lower() and ql not in str(e["pno"]) and ql not in (e["title"] or "").lower():
                continue
            out.append(e)
        return sorted(out, key=lambda x: (x["center_name"], x["dept_name"], x["name"]))

    @staticmethod
    def _under(did, ancestor, depts):
        seen = set()
        while did in depts and did not in seen:
            if did == ancestor:
                return True
            seen.add(did)
            did = depts[did]["parent"]
        return did == ancestor

    # ------------------------------------------------------------ raw data for a range
    def _load_range(self, d1, d2):
        db, q = self.db, self.db.query
        c = S["CheckInOut"]
        p = defaultdict(list)
        for r in q(f"SELECT {c['pno']} AS pno, {c['time']} AS t, {c['type']} AS ty, {c['serial']} AS sn FROM {c['table']} "
                   f"WHERE {c['time']} >= ? AND {c['time']} < ?",
                   (db.dt(datetime.combine(d1, datetime.min.time()) - timedelta(hours=6)),
                    db.dt(datetime.combine(d2, datetime.min.time()) + timedelta(days=1, hours=10)))):
            try:
                p[int(r["pno"])].append((datetime.strptime(str(r["t"])[:19], DT), str(r["ty"]), r["sn"]))
            except (TypeError, ValueError):
                continue
        for v in p.values():
            v.sort(key=lambda x: x[0])
        so = S["ShiftOverwrite"]
        ov = defaultdict(list)
        try:
            for r in q(f"SELECT {so['pno']} AS pno, {so['date']} AS d, {so['start']} AS st, {so['end']} AS en, {so['type']} AS ty, "
                       f"{so['comments']} AS cm FROM {so['table']} WHERE {so['date']} >= ? AND {so['date']} <= ?",
                       (db.dt(d1), db.dt(datetime.combine(d2, datetime.max.time()).replace(microsecond=0)))):
                try:
                    ov[(int(r["pno"]), str(r["d"])[:10])].append(r)
                except (TypeError, ValueError):
                    continue
        except Exception:
            pass
        months = set()
        x = d1.replace(day=1)
        while x <= d2:
            months.add((x.year, x.month))
            x = (x + timedelta(days=32)).replace(day=1)
        m0 = d1.replace(day=1)
        m1 = (d2.replace(day=1) + timedelta(days=32)).replace(day=1)
        us = defaultdict(list)
        u = S["UserShifts"]
        try:
            for r in q(f"SELECT {u['pno']} AS pno, {u['date']} AS d, {u['tt']} AS tt, {u['endday']} AS ed FROM {u['table']} "
                       f"WHERE {u['date']} >= ? AND {u['date']} < ?", (db.dt(m0), db.dt(m1))):
                dd = _d(r["d"])
                us[(int(r["pno"]), dd.year, dd.month)].append((dd.day, int(r["ed"] or 31), r["tt"]))
        except Exception:
            pass
        ds = {}
        dsh = S["DepartmentShifts"]
        try:
            for r in q(f"SELECT {dsh['dept']} AS dept, {dsh['date']} AS d, {dsh['tt']} AS tt FROM {dsh['table']} "
                       f"WHERE {dsh['date']} >= ? AND {dsh['date']} < ?", (db.dt(m0), db.dt(m1))):
                dd = _d(r["d"])
                ds[(r["dept"], dd.year, dd.month)] = r["tt"]
        except Exception:
            pass
        return p, ov, us, ds

    def shift_for(self, emp, day, us=None, ds=None):
        ref = self.ref()
        tts = ref["timetables"]
        tid = None
        for start, endd, tt in sorted((us or {}).get((emp["pno"], day.year, day.month), []), reverse=True):
            if start <= day.day <= endd:
                tid = tt
                break
        if tid is None and ds:
            tid = ds.get((emp["dept"], day.year, day.month))
        if tid is None or tid not in tts:
            tid = emp["tt"] if emp["tt"] in tts else ref["depts"].get(emp["dept"], {}).get("tt")
        return tts.get(tid) or next(iter(tts.values()), {"id": 0, "name": "-", "start": "09:00", "end": "17:00", "late": 15,
                                                          "early": 15, "offdays": [5, 6], "halfday": None})

    # ------------------------------------------------------------ core
    def _compute_days(self, days, now):
        ref = self.ref()
        p, ov, us, ds = self._load_range(min(days), max(days))
        codes = ref["codes"]
        otc = self.cfg.get("overtime") or {}
        thr, rnd_to = int(otc.get("threshold_min", 30)), int(otc.get("round_to_min", 0) or 0)
        out = {d.isoformat(): {} for d in days}
        for e in ref["employees"].values():
            mine = p.get(e["pno"], [])
            idx = 0
            for day in sorted(days):
                tt = self.shift_for(e, day, us, ds)
                iso = day.isoformat()
                rows = ov.get((e["pno"], iso), [])
                beh = {codes.get(int(r["ty"] or -1), {}).get("behaviour") or ("times" if (r["st"] or r["en"]) else "leave") for r in rows}
                times_rows = [r for r in rows if (r["st"] or r["en"]) and (codes.get(int(r["ty"] or -1), {}).get("behaviour") in ("times", "duty", None))]
                tt_half = bool(tt.get("halfday") is not None and day.weekday() == tt["halfday"] and tt.get("hd_start") and tt.get("hd_end"))
                half = tt_half or "halfday" in beh
                st_s, en_s = (tt["hd_start"], tt["hd_end"]) if tt_half else (tt["start"], tt["end"])
                sh = datetime.combine(day, datetime.strptime(st_s, "%H:%M").time())
                eh = datetime.combine(day, datetime.strptime(en_s, "%H:%M").time())
                if eh <= sh:
                    eh += timedelta(days=1)
                if "halfday" in beh:
                    eh = sh + (eh - sh) / 2
                w0, w1 = sh - timedelta(hours=4), eh + timedelta(hours=6)
                while idx < len(mine) and mine[idx][0] < w0:
                    idx += 1
                j, todays = idx, []
                while j < len(mine) and mine[j][0] <= w1:
                    todays.append(mine[j])
                    j += 1
                for r in times_rows:
                    for v in (r["st"], r["en"]):
                        if v:
                            try:
                                todays.append((datetime.strptime(str(v)[:19], DT), "10", "MANUAL"))
                            except ValueError:
                                pass
                todays.sort(key=lambda x: x[0])
                hol = ref["holidays"].get(iso, {})
                holiday = hol.get(e["center"]) or hol.get("ALL")
                working = day.weekday() not in tt["offdays"] and not holiday and "off" not in beh
                status, flags, lin, lout, late, ot, worked, manual, device = None, [], None, None, 0, 0, 0, False, None
                early = 0
                leave_name, code = None, None
                for r in rows:
                    cd = codes.get(int(r["ty"] or -1))
                    if cd and cd["behaviour"] == "leave":
                        leave_name, code = cd["name"], cd["id"]
                if todays:
                    first, last = todays[0][0], todays[-1][0]
                    lin, device = first.strftime("%H:%M"), todays[0][2]
                    manual = any(x[1] == "10" for x in todays)
                    if len(todays) > 1 and (last - first).total_seconds() > 1800:
                        lout = last.strftime("%H:%M")
                        worked = int((last - first).total_seconds() // 60)
                        if working and last < eh - timedelta(minutes=tt.get("early", 15)):
                            flags.append("early_out")
                            early = int((eh - last).total_seconds() // 60)
                    elif day < now.date() or now > eh + timedelta(hours=2):
                        flags.append("missing_out")
                    if not working:
                        status = "present"
                        flags.append("extra_day")
                        ot = worked
                    else:
                        lm = int((first - sh).total_seconds() // 60)
                        if lm > tt["late"] and "duty" not in beh:
                            status, late = "late", lm
                        else:
                            status = "present"
                        ot = max(0, worked - int((eh - sh).total_seconds() // 60))
                    if "overtime" in beh:
                        ot = worked
                    if ot < thr:
                        ot = 0
                    elif rnd_to:
                        ot = (ot // rnd_to) * rnd_to
                    if ot:
                        flags.append("overtime")
                    if leave_name:
                        flags.append("leave_but_present")
                elif "absent" in beh:
                    status = "absent"
                elif "duty" in beh:
                    status = "present"
                    flags.append("on_duty")
                elif holiday:
                    status = "holiday"
                elif not working:
                    status = "off"
                elif leave_name:
                    status = "leave"
                elif day > now.date() or (day == now.date() and now < sh + timedelta(minutes=tt["late"])):
                    status = "pending"
                else:
                    status = "absent"
                if "absent" in beh and status in ("present", "late"):
                    status = "absent"
                if half:
                    flags.append("half_day")
                if "short_leave" in beh:
                    flags.append("short_leave")
                notes = "; ".join(f"{codes.get(int(r['ty'] or -1), {}).get('name', 'Code ' + str(r['ty']))}"
                                  f"{': ' + str(r['cm']) if r['cm'] else ''}" for r in rows) or None
                out[iso][e["pno"]] = (iso, status, lin, lout, late, ot, bool(holiday and holiday[1] and ot), worked,
                                      tuple(flags), device, tt["name"], st_s, en_s, manual, leave_name, code,
                                      holiday[0] if holiday else None, notes, early)
        return out

    def _ensure(self, d1, d2, now):
        need = []
        with self._lock:
            day = d1
            while day <= d2:
                iso = day.isoformat()
                hit = self._days.get(iso)
                fresh_needed = day >= now.date() - timedelta(days=1)
                if hit is None or (fresh_needed and time.time() - hit[0] > FRESH_SECONDS):
                    need.append(day)
                else:
                    self._days.move_to_end(iso)
                day += timedelta(days=1)
        if need:
            # compute in runs of consecutive days to keep each database read small
            runs, cur = [], [need[0]]
            for x in need[1:]:
                if (x - cur[-1]).days == 1 and len(cur) < 31:
                    cur.append(x)
                else:
                    runs.append(cur)
                    cur = [x]
            runs.append(cur)
            for run in runs:
                res = self._compute_days(run, now)
                with self._lock:
                    for iso, rows in res.items():
                        self._days[iso] = (time.time(), rows)
                        self._days.move_to_end(iso)
                    while len(self._days) > max(CACHE_DAYS, (d2 - d1).days + 2):
                        self._days.popitem(last=False)

    def compute(self, d1, d2, employees, now=None):
        """{pno: {iso: row}} for the given employees and dates"""
        now = now or datetime.now()
        self.ref()
        self._ensure(d1, d2, now)
        out = {e["pno"]: {} for e in employees}
        with self._lock:
            day = d1
            while day <= d2:
                iso = day.isoformat()
                rows = self._days[iso][1]
                for e in employees:
                    t = rows.get(e["pno"])
                    if t is not None:
                        r = dict(zip(FIELDS, t))
                        r["flags"] = list(t[8])
                        out[e["pno"]][iso] = r
                day += timedelta(days=1)
        return out

    def day_status_counts(self, d1, d2, employees, now=None):
        """{iso: {status: n}} without building full rows (fast path for trends)"""
        now = now or datetime.now()
        self.ref()
        self._ensure(d1, d2, now)
        pset = {e["pno"] for e in employees}
        out = {}
        with self._lock:
            day = d1
            while day <= d2:
                iso = day.isoformat()
                cnt = defaultdict(int)
                for pno, t in self._days[iso][1].items():
                    if pno in pset:
                        cnt[t[1]] += 1
                out[iso] = cnt
                day += timedelta(days=1)
        return out

    @staticmethod
    def summarize(days):
        s = {"present": 0, "late": 0, "absent": 0, "leave": 0, "holiday": 0, "off": 0, "pending": 0,
             "late_min": 0, "ot_min": 0, "ot_double_min": 0, "worked_min": 0, "missing_out": 0, "early_out": 0,
             "working_days": 0, "leave_by_type": {}}
        for r in days.values():
            s[r["status"]] += 1
            s["late_min"] += r["late_min"]
            s["ot_min"] += r["ot_min"]
            if r.get("ot_double"):
                s["ot_double_min"] += r["ot_min"]
            s["worked_min"] += r["worked_min"]
            if "missing_out" in r["flags"]:
                s["missing_out"] += 1
            if "early_out" in r["flags"]:
                s["early_out"] += 1
            if r["status"] == "leave":
                k = r.get("leave_type") or "Leave"
                s["leave_by_type"][k] = s["leave_by_type"].get(k, 0) + 1
            if r["status"] in ("present", "late", "absent", "leave"):
                s["working_days"] += 1
        attended = s["present"] + s["late"]
        s["attendance_rate"] = round(100 * attended / s["working_days"], 1) if s["working_days"] else None
        return s

    def leave_used(self, year, pnos=None):
        """{pno: {code: days}} counted from ShiftOverwrite, as the old software does for the CL limit"""
        so = S["ShiftOverwrite"]
        out = defaultdict(lambda: defaultdict(int))
        codes = self.ref()["codes"]
        lids = [c for c, v in codes.items() if v["behaviour"] == "leave"]
        if not lids:
            return out
        rows = self.db.query(f"SELECT {so['pno']} AS pno, {so['type']} AS ty, COUNT(*) AS n FROM {so['table']} "
                             f"WHERE {so['date']} >= ? AND {so['date']} < ? GROUP BY {so['pno']}, {so['type']}",
                             (self.db.dt(date(year, 1, 1)), self.db.dt(date(year + 1, 1, 1))))
        for r in rows:
            try:
                pno, ty = int(r["pno"]), int(r["ty"])
            except (TypeError, ValueError):
                continue
            if ty in lids and (pnos is None or pno in pnos):
                out[pno][ty] += int(r["n"])
        return out

    def first_date(self):
        c = S["CheckInOut"]
        r = self.db.query(f"SELECT MIN({c['time']}) AS m FROM {c['table']}")
        m = r[0]["m"] if r else None
        return _d(m) if m else date.today()

    def latest_date(self):
        c = S["CheckInOut"]
        r = self.db.query(f"SELECT MAX({c['time']}) AS m FROM {c['table']}")
        m = r[0]["m"] if r else None
        if not m:
            return date.today()
        last = (datetime.strptime(str(m)[:19], DT) - timedelta(hours=6)).date()
        return min(last, date.today())
