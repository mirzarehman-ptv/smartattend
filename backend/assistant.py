"""
Attendance assistant: answers questions in English or Roman Urdu.

1. If a Claude API key is set in Settings, Claude turns the question into a
   small JSON "plan" (intent + period + station + person). Claude never writes
   SQL and never sees the database - it only chooses from the intents below.
2. Without a key (or offline) a built-in rule parser does the same job.
The answer itself is always computed locally from the attendance engine.
"""
import json
import re
import urllib.request
from datetime import date, timedelta

from insights import anomalies, device_status

URDU_HINTS = ["kaun", "kitne", "kitna", "kya", "aaj", "kal", "mahine", "hafte", "sab se", "zyada", "ziada",
              "dair", "der ", "chutti", "chhutti", "hazir", "haazir", "nahi", "batao", "dikhao", "wala", "kis",
              "koi", "ajeeb", "mein", " hai", "aaye", "hazri", "konsi", "kaunsi", "ki "]

INTENTS = ["came_after", "late_by", "late_top", "absent_list", "summary", "overtime_top", "devices", "employee", "leave_list",
           "insights", "missing_out", "help"]


def _is_urdu(q):
    ql = " " + q.lower() + " "
    return sum(1 for w in URDU_HINTS if w in ql) >= 1


def _period(q, ref):
    ql = q.lower()
    m = re.search(r"(last|pichle|pichhle)\s+(\d+)\s+(days|din)", ql)
    if m:
        n = int(m.group(2))
        return ref - timedelta(days=n - 1), ref, f"last {n} days"
    if any(w in ql for w in ["yesterday", " kal ", "kal ki", "kal ka", "kal kaun", "kal kitne"]) or ql.startswith("kal "):
        d = ref - timedelta(days=1)
        return d, d, "yesterday"
    if any(w in ql for w in ["last month", "pichle mahine", "pichhle mahine", "guzishta mahine"]):
        first = ref.replace(day=1)
        last = first - timedelta(days=1)
        return last.replace(day=1), last, "last month"
    if any(w in ql for w in ["this month", "is mahine", "month", "mahine"]):
        return ref.replace(day=1), ref, "this month"
    if any(w in ql for w in ["last week", "pichle hafte"]):
        end = ref - timedelta(days=ref.weekday() + 1)
        return end - timedelta(days=6), end, "last week"
    if any(w in ql for w in ["this week", "is hafte", "week", "hafte"]):
        return ref - timedelta(days=ref.weekday()), ref, "this week"
    if any(w in ql for w in ["today", "aaj"]):
        return ref, ref, "today"
    return None


GENERIC = {"ptv", "pakistan", "tv", "and", "the", "of", "station", "center", "centre", "network"}
ALIASES = {"hq": "headquarter", "headquarters": "headquarter", "head office": "headquarter", "kashmir": "kashmir",
           "azad kashmir": "ajk", "drama": "drama", "academy": "academy"}


def match_centers(ql, centers):
    """Find the station(s) a question is about.
    Returns (id, label) for one station, ([ids], label) for a city with several stations, or (None, None)."""
    ql = " " + re.sub(r"[^a-z0-9 ]", " ", ql.lower()) + " "
    for a, b in ALIASES.items():
        ql = ql.replace(f" {a} ", f" {b} ")
    words = {cid: [w for w in re.sub(r"[^a-z0-9 ]", " ", n.lower()).split()] for cid, n in centers.items()}
    count = {}
    for ws in words.values():
        for w in set(ws):
            count[w] = count.get(w, 0) + 1
    # 1. full station name
    for cid, n in sorted(centers.items(), key=lambda x: -len(x[1])):
        if all(count[w] > 1 for w in words[cid] if w not in GENERIC):
            continue   # e.g. "Karachi" is also part of "CSO Karachi": treat it as the city below
        if " " + " ".join(words[cid]) + " " in ql:
            return cid, n
    # 2. a word that belongs to only one station (news, home, sports, academy, cso, ajk, lahore ...)
    hits = {cid for cid, ws in words.items() for w in ws if w not in GENERIC and count[w] == 1 and f" {w} " in ql}
    if len(hits) == 1:
        cid = hits.pop()
        return cid, centers[cid]
    if len(hits) > 1:
        ids = sorted(hits)
        return ids, ", ".join(centers[i] for i in ids)
    # 3. a city shared by several stations (islamabad, karachi)
    for w, n in sorted(count.items(), key=lambda x: -x[1]):
        if n > 1 and w not in GENERIC and f" {w} " in ql:
            ids = sorted(cid for cid, ws in words.items() if w in ws)
            return ids, f"{w.title()} ({len(ids)} stations)"
    return None, None


def rule_plan(q, engine):
    ql = q.lower()
    plan = {"intent": "help", "period": None, "center": None, "employee": None, "limit": 10}
    m = re.search(r"top\s+(\d+)|(\d+)\s+(log|logon|people|staff|employees)", ql)
    if m:
        plan["limit"] = int(m.group(1) or m.group(2))
    plan["center"], plan["center_label"] = match_centers(ql, engine.ref()["centers"])
    pm = re.search(r"\b(\d{4,6})\b", ql)
    if pm and int(pm.group(1)) in engine.ref()["employees"]:
        plan["employee"] = int(pm.group(1))
    tm = re.search(r"\b(\d{1,2})[:.](\d{2})\b", ql)
    lb = None
    if any(w in ql for w in ["late", "dair", "der se", "der say", "lait", "der sy"]):
        mm = re.search(r"(\d{1,3})\s*(min|mnt|mint)", ql)
        hh = re.search(r"(\d{1,2}|ek|aik|one|do|two|teen|three)\s*(ghant|hour|hr)", ql)
        if mm:
            lb = int(mm.group(1))
        elif re.search(r"(aadha|adha|half)\s*(ghant|hour)", ql):
            lb = 30
        elif hh:
            n = {"ek": 1, "aik": 1, "one": 1, "do": 2, "two": 2, "teen": 3, "three": 3}.get(hh.group(1)) or int(hh.group(1))
            lb = n * 60
    if lb and not tm:
        plan["intent"], plan["late_by"] = "late_by", lb
    elif tm and any(w in ql for w in ["baad", " bad ", "after", "later than", "ke bad", "se der"]) and int(tm.group(1)) < 24:
        plan["intent"], plan["time"] = "came_after", f"{int(tm.group(1)):02d}:{tm.group(2)}"
    elif any(w in ql for w in ["device", "machine", "offline", "online", "band hai", "scanner"]):
        plan["intent"] = "devices"
    elif any(w in ql for w in ["proxy", "anomal", "unusual", "suspicious", "masla", "problem", "issue", "insight", "ajeeb"]):
        plan["intent"] = "insights"
    elif any(w in ql for w in ["overtime", " ot ", "ot ", "zyada der tak", "extra hours"]):
        plan["intent"] = "overtime_top"
    elif any(w in ql for w in ["forgot", "missing", "punch out", "single punch", "bhool"]):
        plan["intent"] = "missing_out"
    elif any(w in ql for w in ["late", "dair", "der se", "der say", "latecomer", "lait"]):
        plan["intent"] = "late_top"
    elif any(w in ql for w in ["absent", "ghair hazir", "gair hazir", "ghair haazir", "nahi aaye", "nahi aya", "nahi aay", "missing staff"]):
        plan["intent"] = "absent_list"
    elif any(w in ql for w in ["leave", "chutti", "chhutti", "chuttiyan"]):
        plan["intent"] = "leave_list"
    elif any(w in ql for w in ["attendance", "hazri", "haazri", "present", "kitne", "how many", "summary", "report"]):
        plan["intent"] = "summary"
    if plan["employee"] and plan["intent"] in ("help", "summary", "late_top"):
        plan["intent"] = "employee"
    if plan["intent"] in ("help", "summary", "late_top", "absent_list", "leave_list") and not plan["employee"]:
        # a person's full name ("Uzma Mirza ki hazri") means that person
        for e in engine.ref()["employees"].values():
            if e["name"].lower() in ql:
                plan["employee"], plan["intent"] = e["pno"], "employee"
                break
    plan["_period"] = _period(q, engine.latest_date())
    return plan


def claude_plan(q, engine, cfg):
    key = (cfg.get("ai") or {}).get("anthropic_api_key")
    if not key:
        return None
    centers = {str(k): v for k, v in engine.ref()["centers"].items()}
    system = ("You convert questions about staff attendance into a JSON plan. Reply with JSON only: "
              '{"intent": one of ' + json.dumps(INTENTS) + ', "period": one of ["today","yesterday","this week",'
              '"last week","this month","last month","last N days"] or null, "days": number or null, '
              '"center": station id, or a list of ids when the question names a city with several stations, or null, "employee_name": string or null, "employee_pno": number or null, '
              '"limit": number}. Stations: ' + json.dumps(centers) + ". Questions may be in English, Urdu or Roman Urdu.")
    body = json.dumps({"model": cfg["ai"].get("model") or "claude-sonnet-5-5", "max_tokens": 300, "system": system,
                       "messages": [{"role": "user", "content": q}]}).encode()
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, method="POST", headers={
        "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read())
    text = "".join(b.get("text", "") for b in data.get("content", []))
    m = re.search(r"\{.*\}", text, re.S)
    p = json.loads(m.group(0))
    plan = {"intent": p.get("intent") if p.get("intent") in INTENTS else "help",
            "center": ([int(x) for x in p["center"]] if isinstance(p.get("center"), list) else int(p["center"]) if p.get("center") else None), "limit": int(p.get("limit") or 10),
            "employee": p.get("employee_pno")}
    if not plan["employee"] and p.get("employee_name"):
        for e in engine.ref()["employees"].values():
            if p["employee_name"].lower() in e["name"].lower():
                plan["employee"] = e["pno"]
                break
    per = p.get("period")
    phrase = per or ""
    if per == "last N days" and p.get("days"):
        phrase = f"last {int(p['days'])} days"
    plan["_period"] = _period(phrase, engine.latest_date()) if phrase else None
    if isinstance(plan["center"], list):
        plan["center_label"] = ", ".join(centers.get(str(c), str(c)) for c in plan["center"])
    return plan


def _label_ur(label):
    m = re.match(r"last (\d+) days", label)
    if m:
        return f"Pichle {m.group(1)} din"
    m = re.match(r"on (.+) \(latest data\)", label)
    if m:
        return f"{m.group(1)} ko (taaza tareen data)"
    return {"today": "Aaj", "yesterday": "Kal", "this month": "Is mahine", "last month": "Pichle mahine",
            "this week": "Is hafte", "last week": "Pichle hafte"}.get(label, label)


def _cap(s):
    return s[:1].upper() + s[1:] if s else s


def _fmt_h(minutes):
    return f"{minutes // 60}h {minutes % 60:02d}m"


def answer(q, engine, cfg, scope_center=None):
    used = "rules"
    plan = None
    try:
        plan = claude_plan(q, engine, cfg)
        if plan:
            used = "claude"
    except Exception:
        plan = None
    if not plan:
        plan = rule_plan(q, engine)
    if scope_center:
        plan["center"] = scope_center
        emp_ref = engine.ref()["employees"]
        cur = emp_ref.get(int(plan["employee"])) if str(plan.get("employee") or "").isdigit() else None
        if cur and cur["center"] != scope_center:
            ql = q.lower()   # same name in the user's own station?
            own = [e for e in emp_ref.values() if e["center"] == scope_center and e["name"].lower() in ql]
            plan["employee"] = own[0]["pno"] if own else plan["employee"]
    ur = _is_urdu(q)
    ref = engine.latest_date()
    centers = engine.ref()["centers"]
    multi = isinstance(plan["center"], list)
    cname = plan.get("center_label") if multi else (centers.get(plan["center"]) if plan["center"] else None)
    one = plan["center"] if plan["center"] and not multi else None
    where = f" at {cname}" if cname else ""
    where_ur = f" {cname} mein" if cname else ""
    intent = plan["intent"]
    default_month = intent in ("late_top", "overtime_top", "missing_out", "leave_list", "employee")
    d1, d2, plabel = plan.get("_period") or ((ref.replace(day=1), ref, "this month") if default_month else (ref, ref, "today"))
    if plabel == "today" and ref != date.today():
        plabel = f"on {ref.strftime('%d %b')} (latest data)"
    emps = engine.filter_employees(center=plan["center"])
    plabel_en = plabel
    if ur:
        plabel = _label_ur(plabel)
    res = {"intent": intent, "engine": used, "period": {"from": d1.isoformat(), "to": d2.isoformat(), "label": plabel_en},
           "center": plan["center"], "center_label": cname, "answer": "", "table": None, "link": None}

    if intent == "help":
        res["answer"] = ("Main attendance ke sawalon ka jawab de sakta hoon. Misal ke taur par: "
                         "\"Aaj Karachi mein kaun absent hai?\", \"Is mahine sab se zyada late kaun aaya?\", "
                         "\"Konsi device offline hai?\", \"10234 ki attendance dikhao\", \"Koi ajeeb pattern?\"") if ur else (
                         "I can answer attendance questions. Try: \"Who is absent in Karachi today?\", "
                         "\"Who was late most this month?\", \"Which devices are offline?\", "
                         "\"Show attendance for 10234\", \"Any unusual patterns?\"")
        return res

    if intent == "devices":
        devs = [d for d in device_status(engine, cfg.get("device_offline_hours", 24))
                if not plan["center"] or d["center"] in (plan["center"] if multi else [plan["center"]])]
        off = [d for d in devs if d["status"] == "offline"]
        if ur:
            res["answer"] = (f"{len(devs)} mein se {len(off)} device offline hain." if off else f"Sab {len(devs)} devices online hain.")
        else:
            res["answer"] = (f"{len(off)} of {len(devs)} devices are offline." if off else f"All {len(devs)} devices are online.")
        res["table"] = {"columns": ["Station", "Device", "Status", "Last punch", "Punches (24h)"],
                        "rows": [[d["center_name"], d["serial"], d["status"], d["last_punch"], d["punches_24h"]] for d in devs]}
        res["link"] = "#/devices"
        return res

    if intent == "insights":
        items = anomalies(engine, ref, center=plan["center"], offline_hours=cfg.get("device_offline_hours", 24))
        res["answer"] = (f"{len(items)} cheezein tawajjo talab hain:" if ur else f"{len(items)} things need attention:") if items else (
            "Koi ghair mamooli pattern nahi mila." if ur else "Nothing unusual found.")
        res["table"] = {"columns": ["Priority", "Finding", "Detail"], "rows": [[i["severity"], i["title"], i["detail"]] for i in items]}
        res["link"] = "#/dashboard"
        return res

    if intent == "employee" and plan.get("employee"):
        e = engine.ref()["employees"].get(int(plan["employee"]))
        if e and scope_center and e["center"] != scope_center:
            e = None   # staff of other stations stay hidden from station users
        if not e:
            res["answer"] = ("Is PNo ya naam ka koi shakhs aap ke station mein nahi mila." if _is_urdu(q) else "No one with that name or PNo in your station.")
            return res
        days = engine.compute(d1, d2, [e])[e["pno"]]
        s = engine.summarize(days)
        rate = f"{s['attendance_rate']}%" if s["attendance_rate"] is not None else "-"
        if ur:
            res["answer"] = (f"{e['name']} ({e['pno']}, {e['title']}, {e['center_name']}) — {plabel}: "
                             f"{s['present'] + s['late']} din hazir, {s['late']} din late, {s['absent']} absent, "
                             f"{s['leave']} chutti. Attendance {rate}, overtime {_fmt_h(s['ot_min'])}.")
        else:
            res["answer"] = (f"{e['name']} ({e['pno']}, {e['title']}, {e['center_name']}), {plabel}: "
                             f"present {s['present'] + s['late']} days, late {s['late']}, absent {s['absent']}, "
                             f"leave {s['leave']}. Attendance {rate}, overtime {_fmt_h(s['ot_min'])}.")
        res["table"] = {"columns": ["Date", "Status", "In", "Out", "Late (min)", "OT (min)"],
                        "rows": [[r["date"], r["status"], r["in"] or "", r["out"] or "", r["late_min"] or "", r["ot_min"] or ""]
                                 for r in days.values() if r["status"] != "off"]}
        res["link"] = f"#/employee/{e['pno']}?month={d2.strftime('%Y-%m')}"
        return res

    data = engine.compute(d1, d2, emps)
    lim = max(1, min(plan.get("limit") or 10, 100))

    if intent == "late_by" and plan.get("late_by"):
        lb = plan["late_by"]
        lbl = f"{lb // 60} ghanta" if lb % 60 == 0 and lb >= 60 else f"{lb} minute"
        lbl_en = f"{lb // 60} hour{'s' if lb > 60 else ''}" if lb % 60 == 0 and lb >= 60 else f"{lb} min"

        def _late(r):
            if not (r["in"] and r["shift_start"] and r["status"] in ("present", "late")):
                return None
            d = (int(r["in"][:2]) * 60 + int(r["in"][3:5])) - (int(r["shift_start"][:2]) * 60 + int(r["shift_start"][3:5]))
            d = d + 1440 if d < -720 else d - 1440 if d > 720 else d
            return d if d >= lb else None
        rows = sorted([(r["date"], e, r, _late(r)) for e in emps for r in data[e["pno"]].values() if _late(r) is not None],
                      key=lambda x: (x[0], -x[3]), reverse=False)
        rows.sort(key=lambda x: -x[3])
        res["answer"] = (f"{plabel}{where_ur} {len(rows)} log apni shift ke shuru hone se {lbl} ya zyada late aaye (har shift ke hisab se)."
                         if ur else f"{len(rows)} people came {lbl_en} or more after their own shift start{where}, {plabel}.")
        res["table"] = {"columns": ["Date", "PNo", "Name", "Station", "Shift starts", "Came in", "Late by (min)"],
                        "rows": [[dd, e["pno"], e["name"], e["center_name"], r["shift_start"], r["in"], m] for dd, e, r, m in rows[:300]]}
        res["link"] = f"#/attendance?date={d1.isoformat()}" + (f"&to={d2.isoformat()}" if d2 != d1 else "") + f"&late_by={lb}&sort=late" + (f"&center={one}" if one else "")
        return res

    if intent == "came_after" and plan.get("time"):
        t = plan["time"]
        rows = sorted([(r["date"], e, r) for e in emps for r in data[e["pno"]].values() if r["in"] and r["in"] > t],
                      key=lambda x: (x[0], x[2]["in"]), reverse=True)
        res["answer"] = (f"{plabel}{where_ur} {len(rows)} log {t} ke baad aaye." if ur else f"{len(rows)} arrivals after {t}{where}, {plabel}.")
        res["table"] = {"columns": ["Date", "PNo", "Name", "Station", "Shift starts", "Came in"],
                        "rows": [[dd, e["pno"], e["name"], e["center_name"], r["shift_start"], r["in"]] for dd, e, r in rows[:300]]}
        res["link"] = f"#/attendance?date={d1.isoformat()}" + (f"&to={d2.isoformat()}" if d2 != d1 else "") + f"&after={t}&sort=in_desc" + (f"&center={one}" if one else "")
        return res

    if intent in ("late_top", "overtime_top", "missing_out", "leave_list"):
        key = {"late_top": "late", "overtime_top": "ot_min", "missing_out": "missing_out", "leave_list": "leave"}[intent]
        rows = []
        for e in emps:
            s = engine.summarize(data[e["pno"]])
            if s[key] > 0:
                rows.append((s[key], s, e))
        rows.sort(key=lambda x: -x[0])
        top = rows[:lim]
        if intent == "late_top" and d1 == d2:
            rows.sort(key=lambda x: -x[1]["late_min"])
            top = rows[:lim]
            cols = ["PNo", "Name", "Station", "Arrived", "Late by"]
            tr = [[e["pno"], e["name"], e["center_name"], data[e["pno"]][d1.isoformat()]["in"], f"{s['late_min']} min"] for _, s, e in top]
            if top:
                lead = top[0][2]["name"]
                res["answer"] = (f"{plabel}{where_ur} {len(rows)} log late aaye. Sab se zyada der: {lead} ({top[0][1]['late_min']} minute)." if ur
                                 else f"{len(rows)} staff arrived late{where}, {plabel}. Latest: {lead}, {top[0][1]['late_min']} minutes late.")
            else:
                res["answer"] = "Koi late nahi aaya." if ur else f"Nobody was late{where}, {plabel}."
        elif intent == "late_top":
            cols = ["PNo", "Name", "Station", "Late days", "Total late"]
            tr = [[e["pno"], e["name"], e["center_name"], s["late"], _fmt_h(s["late_min"])] for _, s, e in top]
            lead = top[0][2]["name"] if top else None
            res["answer"] = (f"{plabel}{where_ur} {len(rows)} log kam az kam ek din late aaye. Sab se zyada: {lead} ({top[0][1]['late']} din)." if ur
                             else f"{len(rows)} staff were late at least once{where}, {plabel}. Most often: {lead} ({top[0][1]['late']} days).") if top else (
                             "Is dauran koi late nahi aaya." if ur else f"Nobody was late{where}, {plabel}.")
        elif intent == "overtime_top":
            cols = ["PNo", "Name", "Station", "Overtime", "Days with OT"]
            tr = [[e["pno"], e["name"], e["center_name"], _fmt_h(s["ot_min"]),
                   sum(1 for r in data[e["pno"]].values() if r["ot_min"])] for _, s, e in top]
            total = sum(s["ot_min"] for _, s, _ in rows)
            res["answer"] = (f"{plabel}{where_ur} kul overtime {_fmt_h(total)}. Sab se zyada {top[0][2]['name']}: {_fmt_h(top[0][1]['ot_min'])}." if ur
                             else f"Total overtime{where}, {plabel}: {_fmt_h(total)}. Highest: {top[0][2]['name']} with {_fmt_h(top[0][1]['ot_min'])}.") if top else "No overtime."
        elif intent == "missing_out":
            cols = ["PNo", "Name", "Station", "Days without punch-out"]
            tr = [[e["pno"], e["name"], e["center_name"], s["missing_out"]] for _, s, e in top]
            res["answer"] = (f"{len(rows)} log ne {plabel} kabhi na kabhi punch out nahi kiya." if ur
                             else f"{len(rows)} staff missed a punch-out at least once{where}, {plabel}.")
        else:
            cols = ["PNo", "Name", "Station", "Leave days"]
            tr = [[e["pno"], e["name"], e["center_name"], s["leave"]] for _, s, e in top]
            total = sum(s["leave"] for _, s, _ in rows)
            res["answer"] = (f"{plabel}{where_ur} {len(rows)} logon ne kul {total} chuttiyan lein." if ur
                             else f"{len(rows)} staff took {total} days of leave{where}, {plabel}.")
        res["table"] = {"columns": cols, "rows": tr}
        res["link"] = f"#/monthly?month={d2.strftime('%Y-%m')}" + (f"&center={one}" if one else "")
        return res

    if intent == "absent_list":
        rows = [(e, r) for e in emps for r in data[e["pno"]].values() if r["status"] == "absent"]
        res["answer"] = (f"{plabel}{where_ur} {len(rows)} absent." if ur else f"{len(rows)} absent{where}, {plabel}.")
        res["table"] = {"columns": ["Date", "PNo", "Name", "Station", "Department"],
                        "rows": [[r["date"], e["pno"], e["name"], e["center_name"], e["dept_name"]] for e, r in rows[:300]]}
        res["link"] = f"#/attendance?date={d2.isoformat()}&status=absent" + (f"&center={one}" if one else "")
        return res

    # summary
    tot = {"present": 0, "late": 0, "absent": 0, "leave": 0}
    per_c = {}
    for e in emps:
        s = engine.summarize(data[e["pno"]])
        for k in tot:
            tot[k] += s[k]
        pc = per_c.setdefault(e["center_name"], {"present": 0, "late": 0, "absent": 0, "leave": 0})
        for k in pc:
            pc[k] += s[k]
    work = sum(tot.values())
    rate = round(100 * (tot["present"] + tot["late"]) / work, 1) if work else 0
    if ur:
        res["answer"] = (f"{plabel}{where_ur} attendance {rate}% rahi: {tot['present'] + tot['late']} hazir "
                         f"({tot['late']} late), {tot['absent']} absent, {tot['leave']} chutti par.")
    else:
        res["answer"] = (f"Attendance{where}, {plabel}: {rate}%. {tot['present'] + tot['late']} present "
                         f"({tot['late']} late), {tot['absent']} absent, {tot['leave']} on leave.")
    rows = []
    for n, pc in sorted(per_c.items()):
        w = sum(pc.values())
        rows.append([n, pc["present"] + pc["late"], pc["late"], pc["absent"], pc["leave"],
                     f"{round(100 * (pc['present'] + pc['late']) / w, 1) if w else 0}%"])
    res["table"] = {"columns": ["Station", "Present", "Late", "Absent", "Leave", "Rate"], "rows": rows}
    res["link"] = f"#/attendance?date={d2.isoformat()}"
    return res


def ask(q, engine, cfg, scope_center=None):
    r = answer(q, engine, cfg, scope_center)
    r["answer"] = _cap(r["answer"])
    return r
