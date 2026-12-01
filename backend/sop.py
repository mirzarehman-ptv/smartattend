"""Month-end calculation from PTV's biometric SOPs.

Sources (uploaded by the user):
  * Circular HP/113/1001/4501, 05 May 2017 - system live from 13.03.2017; no check-in or no check-out = absence;
    two short leaves of two hours a month, the third debits one day of casual/earned leave; shortfall of duty
    hours is worked out at month-end and adjusted against leave; overtime verified from biometric record.
  * Office Order HPP/271/190, 08 Jan 2019 - attendance within 15 minutes of duty start, and at closing time or later;
    failure to check in or out = absence; shift staff follow duty rosters; contract/daily-wage salary and overtime
    verified from biometric record; two short leaves rule repeated.
  * Office Order HPP/271/2171, 26 Apr 2019 (replaces clauses v and vi) -
      v.  forgot / outdoor duty: inform the Administration / Biometric Cell the next day, with justification,
          through the Head of Department;
      vi. late arrival or early leaving: earned leave deducted at 7 hours = 1 leave (6 hours for shift staff),
          totalled at month-end; hours worked beyond office timings are set against late / short attendance.
  * Circular HSA/2388/Biometric/2334, 30 Sep 2024 - every exemption from biometric attendance withdrawn.

All numbers are adjustable in Settings (config["sop"]).
"""
import calendar
from datetime import date, datetime, timedelta

DEFAULTS = {
    "hours_per_leave": 7,           # general staff: 7 hours short = 1 earned leave
    "hours_per_leave_shift": 6,     # shift staff
    "short_leaves_free": 2,         # per month
    "short_leave_minutes": 120,     # each short leave covers up to 2 hours
    "single_punch_is_absent": True, # failure to check in or out = absence
    "extra_offsets_short": True,    # extra hours beyond timings adjusted against late/short
    "shift_staff": "auto",          # auto | list of TimeTable IDs
    "request_within_days": 1,       # forgot to punch: inform next day
}


def rules(cfg):
    return {**DEFAULTS, **(cfg.get("sop") or {})}


def _mins(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[3:5])


def is_shift_day(r, rl, tt_ids_by_name):
    """A day worked on a shift timetable: listed in Settings, or (auto) starting outside 07:00-10:59 or
    shorter than 7 hours."""
    if isinstance(rl["shift_staff"], list):
        return tt_ids_by_name.get(r["shift"]) in {int(x) for x in rl["shift_staff"]}
    if not r.get("shift_start") or not r.get("shift_end"):
        return False
    st, en = _mins(r["shift_start"]), _mins(r["shift_end"])
    length = (en - st) % 1440 or 1440
    return not (7 * 60 <= st < 11 * 60) or length < 7 * 60


def month_bounds(ym):
    y, m = int(ym[:4]), int(ym[5:7])
    return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])


def calculate(engine, cfg, emps, d1, d2):
    rl = rules(cfg)
    d2 = min(d2, engine.latest_date())
    data = engine.compute(d1, d2, emps)
    ttn = {t["name"]: t["id"] for t in engine.ref()["timetables"].values()} if isinstance(engine.ref().get("timetables"), dict) else {}
    out = []
    for e in emps:
        days = [data[e["pno"]][k] for k in sorted(data[e["pno"]])]
        late_m = early_m = extra_m = excused = 0
        single = absent = late_days = early_days = shift_days = work_days = 0
        sl_used, sl_extra = 0, 0
        for r in days:
            if r["status"] in ("present", "late", "absent", "leave"):
                work_days += 1
            if r["status"] == "absent":
                absent += 1
            if r["status"] not in ("present", "late"):
                continue
            if is_shift_day(r, rl, ttn):
                shift_days += 1
            if "missing_out" in r["flags"] and "extra_day" not in r["flags"]:
                single += 1
                if rl["single_punch_is_absent"]:
                    continue   # a day without check-out is an absence; its late minutes are not counted twice
            lm = r["late_min"] or 0
            em = (r.get("early_min") or 0) if "early_out" in r["flags"] else 0
            late_days += 1 if lm else 0
            early_days += 1 if em else 0
            if "short_leave" in r["flags"]:
                if sl_used < rl["short_leaves_free"]:
                    sl_used += 1
                    cover = min(lm + em, rl["short_leave_minutes"])
                    excused += cover
                else:
                    sl_extra += 1          # a whole day of leave is debited, so that day's hours are not counted again
                    excused += lm + em
            late_m += lm
            early_m += em
            extra_m += r["ot_min"] or 0
        short = max(0, late_m + early_m - excused)
        offset = min(short, extra_m) if rl["extra_offsets_short"] else 0
        net = short - offset
        shift_person = shift_days * 2 > (work_days - absent) and shift_days > 0
        per = (rl["hours_per_leave_shift"] if shift_person else rl["hours_per_leave"]) * 60
        el_days, rem = divmod(net, per)
        absent_sop = absent + (single if rl["single_punch_is_absent"] else 0)
        out.append({
            "pno": e["pno"], "name": e["name"], "title": e["title"] or "", "center_name": e["center_name"], "dept_name": e["dept_name"],
            "staff_type": "Shift" if shift_person else "General", "hours_per_leave": per // 60,
            "working_days": work_days, "late_days": late_days, "late_min": late_m, "early_days": early_days, "early_min": early_m,
            "short_leaves": sl_used + sl_extra, "short_leave_excused_min": excused, "short_leaves_over": sl_extra,
            "extra_min": extra_m, "offset_min": offset, "net_short_min": net,
            "el_deduct": el_days, "carry_min": rem,
            "single_punch_days": single, "absent_days": absent, "absent_sop": absent_sop,
            "leave_debit_total": el_days + sl_extra,
        })
    return out, d1, d2, rl


def request_delay(from_iso, requested_at):
    """working days (Mon-Sat) between the attendance day and the day the request was entered"""
    try:
        a = date.fromisoformat(str(from_iso)[:10])
        b = datetime.strptime(str(requested_at)[:10], "%Y-%m-%d").date()
    except ValueError:
        return 0
    n, d = 0, a
    while d < b:
        d += timedelta(days=1)
        if d.weekday() != 6:
            n += 1
    return n
