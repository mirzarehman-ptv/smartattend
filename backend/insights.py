"""
AI insights: statistical anomaly detection that runs fully offline.

  * devices that stopped sending punches
  * stations with an unusual absence spike (z-score against their own history)
  * chronic late arrivals
  * possible proxy ("buddy") punching: two people punching on the same device
    seconds apart, day after day
  * frequent missing out-punches
  * overtime outliers
  * unusually many manual entries
"""
import statistics
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from db import SCHEMA as S


_DEV_CACHE = {}


def device_status(engine, offline_hours=24, now=None):
    key = (id(engine), offline_hours)
    hit = _DEV_CACHE.get(key)
    if now is None and hit and (datetime.now() - hit[0]).total_seconds() < 60:
        return hit[1]
    res = _device_status(engine, offline_hours, now)
    if now is None:
        _DEV_CACHE.clear()
        _DEV_CACHE[key] = (datetime.now(), res)
    return res


def _device_status(engine, offline_hours=24, now=None):
    now = now or datetime.now()
    c = S["CheckInOut"]
    since = engine.db.dt(now - timedelta(days=30))
    rows = engine.db.query(
        f"SELECT {c['serial']} AS sn, {c['sensor']} AS sensor, {c['pno']} AS pno, {c['time']} AS t "
        f"FROM {c['table']} WHERE {c['time']} >= ? AND {c['type']} <> '10'", (since,))
    emps = engine.ref()["employees"]
    centers = engine.ref()["centers"]
    info = {}
    day_ago = now - timedelta(hours=24)
    week_ago = now - timedelta(days=7)
    for r in rows:
        sn = r["sn"] or "?"
        t = datetime.strptime(str(r["t"])[:19], "%Y-%m-%d %H:%M:%S")
        d = info.setdefault(sn, {"serial": sn, "sensor": r["sensor"], "last": t, "today": 0, "week": 0,
                                 "month": 0, "centers": Counter(), "daily": Counter()})
        d["last"] = max(d["last"], t)
        d["month"] += 1
        if t >= day_ago:
            d["today"] += 1
        if t >= week_ago:
            d["week"] += 1
        d["daily"][t.date().isoformat()] += 1
        e = emps.get(int(r["pno"])) if str(r["pno"]).strip().isdigit() else None
        if e:
            d["centers"][e["center"]] += 1
    out = []
    for d in info.values():
        cid = d["centers"].most_common(1)[0][0] if d["centers"] else None
        hours = (now - d["last"]).total_seconds() / 3600
        series = [d["daily"].get((now.date() - timedelta(days=i)).isoformat(), 0) for i in range(13, -1, -1)]
        out.append({"serial": d["serial"], "sensor": d["sensor"], "center": cid, "center_name": centers.get(cid, "Unknown"),
                    "last_punch": d["last"].strftime("%Y-%m-%d %H:%M"), "hours_silent": round(hours, 1),
                    "status": "offline" if hours > offline_hours else "online",
                    "punches_24h": d["today"], "punches_7d": d["week"], "punches_30d": d["month"],
                    "last_14_days": series})
    return sorted(out, key=lambda x: (x["status"] != "offline", x["center_name"], x["serial"]))


def _sev(rank):
    return ["high", "medium", "low"][min(rank, 2)]


def anomalies(engine, ref_date, days=30, center=None, offline_hours=24):
    emps = engine.filter_employees(center=center)
    start = ref_date - timedelta(days=days - 1)
    data = engine.compute(start, ref_date, emps)
    ref = engine.ref()
    items = []

    # 1. devices
    offline_centers = set()
    for d in device_status(engine, offline_hours):
        if d["status"] == "offline":
            offline_centers.add(d["center"])
        in_scope = not center or (d["center"] in {int(c) for c in center} if isinstance(center, (list, tuple, set)) else d["center"] == int(center))
        if d["status"] == "offline" and in_scope:
            items.append({"severity": "high", "kind": "device",
                          "title": f"{d['center_name']} device {d['serial']} is not sending data",
                          "detail": f"Last punch {d['last_punch']} ({int(d['hours_silent'])} hours ago). "
                                    f"Staff at this station will show as absent until it reconnects.",
                          "center": d["center"], "link": "#/devices"})

    # 2. absence spike per station
    by_center = defaultdict(lambda: defaultdict(lambda: [0, 0]))   # center -> date -> [absent, working]
    for e in emps:
        for iso, r in data[e["pno"]].items():
            if r["status"] in ("present", "late", "absent", "leave"):
                cell = by_center[e["center"]][iso]
                cell[1] += 1
                if r["status"] == "absent":
                    cell[0] += 1
    ref_iso = ref_date.isoformat()
    for cid, series in by_center.items():
        if cid in offline_centers:
            continue   # already explained by the device warning
        today = series.get(ref_iso)
        hist = [a / w for iso, (a, w) in series.items() if iso != ref_iso and w >= 5]
        if not today or today[1] < 5 or len(hist) < 8:
            continue
        rate = today[0] / today[1]
        mu, sd = statistics.mean(hist), statistics.pstdev(hist) or 0.01
        z = (rate - mu) / sd
        if z > 2.5 and rate > 0.12:
            items.append({"severity": "high" if z > 4 else "medium", "kind": "absence_spike",
                          "title": f"Unusual absence at {ref['centers'].get(cid)}: {round(rate*100)}% absent",
                          "detail": f"{today[0]} of {today[1]} staff absent on {ref_iso}. "
                                    f"Normal for this station is about {round(mu*100,1)}%.",
                          "center": cid, "link": f"#/attendance?date={ref_iso}&center={cid}&status=absent"})

    # 3. chronic late / 5. missing out / 6. overtime
    late_list, miss_list, ot_vals = [], [], []
    for e in emps:
        s = engine.summarize(data[e["pno"]])
        attended = s["present"] + s["late"]
        if attended >= 8 and s["late"] / attended >= 0.4:
            late_list.append((s["late"] / attended, e, s))
        if s["missing_out"] >= 5:
            miss_list.append((s["missing_out"], e))
        ot_vals.append((s["ot_min"], e))
    late_list.sort(key=lambda x: -x[0])
    if late_list:
        names = ", ".join(f"{e['name']} ({round(p*100)}%)" for p, e, _ in late_list[:4])
        items.append({"severity": "medium", "kind": "chronic_late",
                      "title": f"{len(late_list)} staff were late on 40% or more of their days",
                      "detail": f"Last {days} days. Most frequent: {names}.",
                      "employees": [e["pno"] for _, e, _ in late_list[:20]], "link": "#/monthly?sort=late"})
    if miss_list:
        miss_list.sort(key=lambda x: -x[0])
        names = ", ".join(f"{e['name']} ({n})" for n, e in miss_list[:4])
        items.append({"severity": "low", "kind": "missing_out",
                      "title": f"{len(miss_list)} staff often forget to punch out",
                      "detail": f"5 or more days with a single punch in the last {days} days: {names}. "
                                f"Worked hours and overtime can't be calculated for those days.",
                      "employees": [e["pno"] for _, e in miss_list[:20]], "link": "#/monthly?sort=missing"})
    vals = [v for v, _ in ot_vals if v > 0]
    if len(vals) > 10:
        mu, sd = statistics.mean(vals), statistics.pstdev(vals) or 1
        outl = sorted([(v, e) for v, e in ot_vals if v > mu + 2 * sd], key=lambda x: -x[0])
        if outl:
            names = ", ".join(f"{e['name']} ({round(v/60)} h)" for v, e in outl[:4])
            items.append({"severity": "low", "kind": "overtime",
                          "title": f"{len(outl)} staff have unusually high overtime",
                          "detail": f"More than {round((mu+2*sd)/60)} hours in {days} days, against an average of "
                                    f"{round(mu/60)} hours. Highest: {names}.",
                          "employees": [e["pno"] for _, e in outl[:20]], "link": "#/monthly?sort=ot"})

    # 4. possible proxy punching
    c = S["CheckInOut"]
    rows = engine.db.query(
        f"SELECT {c['pno']} AS pno, {c['time']} AS t, {c['serial']} AS sn FROM {c['table']} "
        f"WHERE {c['time']} >= ? AND {c['time']} < ? AND {c['type']} <> '10'",
        (engine.db.dt(start), engine.db.dt(datetime.combine(ref_date + timedelta(days=1), datetime.min.time()) + timedelta(hours=6))))
    all_rows = rows
    pno_set = {e["pno"] for e in emps}
    by_dev = defaultdict(list)
    for r in all_rows:
        try:
            p = int(r["pno"])
        except (TypeError, ValueError):
            continue
        if p in pno_set:
            by_dev[r["sn"]].append((str(r["t"])[:19], p))
    pair_days = defaultdict(set)
    for sn, lst in by_dev.items():
        lst.sort()
        prev_t, prev_p = None, None
        for t, p in lst:
            tt = datetime.strptime(t, "%Y-%m-%d %H:%M:%S")
            if prev_t and p != prev_p and (tt - prev_t).total_seconds() <= 30:
                pair_days[tuple(sorted((p, prev_p)))].add(t[:10])
            prev_t, prev_p = tt, p
    emp_by = ref["employees"]
    sus = sorted([(len(v), k) for k, v in pair_days.items() if len(v) >= 8], reverse=True)
    for n, (a, b) in sus[:5]:
        ea, eb = emp_by.get(a), emp_by.get(b)
        if not ea or not eb:
            continue
        items.append({"severity": "high", "kind": "proxy",
                      "title": f"Possible proxy punching: {ea['name']} and {eb['name']}",
                      "detail": f"Both punched on the same device within 30 seconds of each other on {n} days "
                                f"({ea['center_name']}). Worth a quiet check of CCTV or the device log.",
                      "employees": [a, b], "center": ea["center"], "link": f"#/employee/{a}"})

    # 7. manual entries
    man = engine.db.query(
        f"SELECT {c['user']} AS u, COUNT(*) AS n FROM {c['table']} WHERE {c['type']} = '10' AND {c['time']} >= ? GROUP BY {c['user']}",
        (engine.db.dt(start),))
    total_manual = sum(int(r["n"]) for r in man)
    if total_manual >= 10:
        items.append({"severity": "low", "kind": "manual",
                      "title": f"{total_manual} attendance entries were added by hand",
                      "detail": f"Manual check-ins in the last {days} days. These bypass the biometric device, "
                                f"so review who added them.", "link": "#/attendance?manual=1"})

    # 8. punches from PNos that are not in the employee list (enrolled on a device, missing in HR records)
    emp_all = ref["employees"]
    unknown = defaultdict(set)
    dev_station = {}
    for dv in device_status(engine, offline_hours):
        dev_station[dv["serial"]] = dv["center"]
    for r in all_rows:
        p = str(r["pno"]).strip()
        if p.isdigit() and int(p) not in emp_all:
            st = dev_station.get(r["sn"])
            if not center or st in (center if isinstance(center, (list, tuple, set)) else [int(center)]):
                unknown[int(p)].add(r["sn"])
    if unknown:
        sample = ", ".join(str(p) for p in sorted(unknown)[:6])
        items.append({"severity": "medium", "kind": "unknown_pno",
                      "title": f"{len(unknown)} ID{'s' if len(unknown) > 1 else ''} punching that are not in the employee list",
                      "detail": f"PNo {sample}{'…' if len(unknown) > 6 else ''}. They are enrolled on a device but missing from Employe, "
                                f"so their attendance is not counted. Add them under Employees.", "link": "#/employees"})

    # 9. device clocks: punches in the future or long before the device's other punches
    now = datetime.now()
    future = defaultdict(int)
    for r in all_rows:
        try:
            if datetime.strptime(str(r["t"])[:19], "%Y-%m-%d %H:%M:%S") > now + timedelta(minutes=15):
                future[r["sn"]] += 1
        except ValueError:
            pass
    for sn, n in future.items():
        items.append({"severity": "medium", "kind": "clock", "title": f"Device {sn} clock looks wrong",
                      "detail": f"{n} punches carry a time in the future. Set the device's date and time, or punches will land on the wrong day.",
                      "link": "#/devices"})

    # 10. same person punching at two different stations on the same day
    seen = defaultdict(set)
    for r in all_rows:
        p = str(r["pno"]).strip()
        if p.isdigit() and int(p) in pno_set:
            st = dev_station.get(r["sn"])
            if st:
                seen[(int(p), str(r["t"])[:10])].add(st)
    multi = [(k, v) for k, v in seen.items() if len(v) > 1]
    if multi:
        people = sorted({k[0] for k, _ in multi})
        names = ", ".join(emp_all[p]["name"] for p in people[:4])
        items.append({"severity": "medium", "kind": "two_stations",
                      "title": f"{len(people)} staff punched at two stations on the same day",
                      "detail": f"{names}. Could be travel or official duty, or a device shared between stations. Worth a check.",
                      "employees": people[:20], "link": f"#/employee/{people[0]}"})

    order = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda x: order[x["severity"]])
    return items
