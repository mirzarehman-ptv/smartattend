"""Station biometric report in the Karachi Center layout.

One table per department: NAME | P.NO | Designation | <Month (working days)>... | Check out Not Mark |
Attendance Not Mark | On Leave | Remarks, with the colour code used by the HR sheet:

  row colour   red      attendance not marked (many days)
               orange   data missing (never punched on any device)
               salmon   check-out not marked (many days)
               green    on leave (many days)
               blue     biometric attachment blank (set by hand)
               yellow   late arrival / early departure only
  NAME cell    yellow   late arrival or early departure;  dark grey = contractual
  P.NO cell    pink     PBE
  leave cell   green    many leave days
  month cell   orange   no data that month although the person punched in other months

Numbers come from the same engine as every other screen. Remarks are generated from the thresholds in
config["station_report"]; each row's colour and remark can be overridden by hand and the override is kept.
"""
import calendar
import json
import os
import threading
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from db import DATA_DIR, SCHEMA as S

DEFAULTS = {
    "notmark_min": 10,       # attendance-not-marked days that make the row red
    "checkout_min": 6,       # check-out-not-marked days that make the row salmon
    "leave_row_min": 12,     # leave days that make the row green ("On Leave")
    "leave_cell_min": 10,    # leave days that colour the On Leave cell green
    "late_min_days": 5,      # late days that colour the NAME cell yellow
    "usually_late_pct": 50,  # late on this share of attended days -> "Usually Came Late"
    "hour_late_avg": 55,     # average minutes late -> "Usually 1 hour Late"
    "early_min_days": 5,     # early departures -> "Early Departure"
}

CATEGORIES = {   # key: (label in colour code, fill, text colour)
    "contract": ("Contractuals", "5E5E5E", "FFFFFF"),
    "notmark": ("Attendance Not Mark", "EE220C", "FFFFFF"),
    "missing": ("Data Missing", "F27200", "FFFFFF"),
    "checkout": ("Checkout  Not Mark", "FF644E", "000000"),
    "pbe": ("PBE’s", "FF42A1", "FFFFFF"),
    "late": ("Late Arrival, Early Departure", "FFD932", "000000"),
    "leave": ("On Leave", "88FA4E", "000000"),
    "blank": ("Biometric Attachment Blank", "56C1FF", "000000"),
}
ROW_CHOICES = ["auto", "none", "notmark", "missing", "checkout", "late", "leave", "blank"]
HEADER_FILL = "BEC0BF"
EMP_TYPES = ["regular", "contract", "pbe"]


# ------------------------------------------------------------------ notes (employee type + manual row overrides)
class Notes:
    """Kept in SA_Notes when that table exists and writes are on; otherwise in a local JSON file."""
    _lock = threading.Lock()

    def __init__(self, db, cfg):
        self.db, self.cfg = db, cfg

    def _use_db(self):
        from db import writes_allowed
        try:
            return self.db.has("SA_Notes") and writes_allowed(self.cfg)
        except Exception:
            return False

    @staticmethod
    def _path():
        os.makedirs(DATA_DIR, exist_ok=True)
        return os.path.join(DATA_DIR, "smartattend-notes.json")

    def _file(self):
        try:
            with open(self._path(), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return {}

    def get_all(self, kind):
        if self._use_db():
            return {r["k"]: r["v"] for r in self.db.query("SELECT KeyText AS k, Value AS v FROM SA_Notes WHERE Kind = ?", (kind,))}
        return dict(self._file().get(kind, {}))

    def set(self, kind, key, value, who=""):
        key = str(key)
        if self._use_db():
            with self.db.tx() as cur:
                cur.execute("DELETE FROM SA_Notes WHERE Kind = ? AND KeyText = ?", (kind, key))
                if value not in (None, ""):
                    cur.execute("INSERT INTO SA_Notes (Kind, KeyText, Value, ChangedBy, ChangedAt) VALUES (?,?,?,?,?)",
                                (kind, key, value, who[:50], self.db.dt(datetime.now().replace(microsecond=0))))
            return
        with self._lock:
            data = self._file()
            bucket = data.setdefault(kind, {})
            if value in (None, ""):
                bucket.pop(key, None)
            else:
                bucket[key] = value
            tmp = self._path() + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=1)
            os.replace(tmp, self._path())


# ------------------------------------------------------------------ building the report
def month_list(d1, d2):
    out, cur = [], d1.replace(day=1)
    while cur <= d2:
        last = date(cur.year, cur.month, calendar.monthrange(cur.year, cur.month)[1])
        out.append((max(cur, d1), min(last, d2)))
        cur = last + timedelta(days=1)
    return out


def period_key(center, d1, d2):
    return f"{center}|{d1.isoformat()}|{d2.isoformat()}"


def _never_punched(db, pnos, before):
    """subset of pnos with no punch at all before `before` (and none in the period - caller checks that)"""
    if not pnos:
        return set()
    c = S["CheckInOut"]
    seen = set()
    lst = sorted(pnos)
    for i in range(0, len(lst), 200):
        chunk = lst[i:i + 200]
        marks = ",".join("?" * len(chunk))
        try:
            for r in db.query(f"SELECT DISTINCT {c['pno']} AS p FROM {c['table']} WHERE {c['pno']} IN ({marks}) AND {c['time']} < ?",
                              tuple(str(p) for p in chunk) + (db.dt(datetime.combine(before, datetime.min.time())),)):
                try:
                    seen.add(int(r["p"]))
                except (TypeError, ValueError):
                    pass
        except Exception:
            return set()   # cannot tell - never call it missing
    return set(pnos) - seen


def build(engine, db, cfg, center, d1, d2, dept=None):
    th = {**DEFAULTS, **(cfg.get("station_report") or {})}
    latest = engine.latest_date()
    d2 = min(d2, latest)
    if d2 < d1:
        d1 = d2
    emps = engine.filter_employees(center=center, dept=dept)
    data = engine.compute(d1, d2, emps)
    months = month_list(d1, d2)
    notes = Notes(db, cfg)
    types = notes.get_all("emptype")
    over = notes.get_all("report")
    pkey = period_key(center, d1, d2)

    people = []
    zero = set()
    for e in emps:
        days = data[e["pno"]]
        per_m = []
        for a, b in months:
            md = [r for iso, r in days.items() if a.isoformat() <= iso <= b.isoformat()]
            per_m.append({
                "attended": sum(1 for r in md if r["status"] in ("present", "late")),
                "working": sum(1 for r in md if r["status"] in ("present", "late", "absent", "leave")),
                "absent": sum(1 for r in md if r["status"] == "absent"),
                "leave": sum(1 for r in md if r["status"] == "leave"),
                "punched": sum(1 for r in md if r["in"] or r["out"]),
            })
        if not any(m["punched"] for m in per_m) and not any(m["leave"] for m in per_m):
            zero.add(e["pno"])
        people.append((e, days, per_m))
    missing_all = _never_punched(db, zero, d1)

    sections = defaultdict(list)
    for e, days, per_m in people:
        vals = list(days.values())
        late_rows = [r for r in vals if r["status"] == "late"]
        attended = sum(m["attended"] for m in per_m)
        # a month with no punches and no leave while other months have real attendance = data missing for that month
        miss_m = [m["punched"] == 0 and m["leave"] == 0 and m["working"] > 0 and any(o["attended"] >= 5 for o in per_m if o is not m)
                  for m in per_m]
        notmark = sum(m["absent"] for m, mm in zip(per_m, miss_m) if not mm)
        leave = sum(m["leave"] for m in per_m)
        checkout = sum(1 for r in vals if "missing_out" in r["flags"])
        early = sum(1 for r in vals if "early_out" in r["flags"])
        late = len(late_rows)
        avg_late = round(sum(r["late_min"] for r in late_rows) / late) if late else 0
        etype = types.get(str(e["pno"]), "regular")
        missing = e["pno"] in missing_all

        late_flag = late >= th["late_min_days"]
        early_flag = early >= th["early_min_days"]
        parts = []
        if missing:
            parts.append("Missing Data")
        else:
            if leave >= th["leave_row_min"] and notmark < th["notmark_min"]:
                parts.append("On Leave")
            if notmark >= th["notmark_min"]:
                parts.append("Attendance not mark")
            if checkout >= th["checkout_min"]:
                parts.append("Checkout not mark")
            if late_flag:
                if avg_late >= th["hour_late_avg"]:
                    parts.append("Usually 1 hour Late")
                elif attended and 100 * late / attended >= th["usually_late_pct"]:
                    parts.append("Usually Came Late")
                else:
                    parts.append("Late Arrival")
            if early_flag:
                parts.append("Early Departure")
            if any(miss_m):
                parts.append("Data missing")
        if missing:
            cat = "missing"
        elif notmark >= th["notmark_min"]:
            cat = "notmark"
        elif leave >= th["leave_row_min"]:
            cat = "leave"
        elif checkout >= th["checkout_min"]:
            cat = "checkout"
        elif late_flag or early_flag:
            cat = "late"
        else:
            cat = "none"
        auto_remark = "/".join(parts)
        o = over.get(f"{pkey}|{e['pno']}")
        o = json.loads(o) if isinstance(o, str) else (o or {})
        row = {
            "pno": e["pno"], "name": e["name"], "title": e["title"] or "", "dept": e["dept"], "dept_name": e["dept_name"],
            "type": etype, "missing": missing,
            "months": [None if missing else m["attended"] for m in per_m],
            "month_missing": [bool(x) and not missing for x in miss_m],
            "working": [m["working"] for m in per_m],
            "checkout": None if missing else checkout, "notmark": None if missing else notmark, "leave": None if missing else leave,
            "late_days": late, "avg_late": avg_late, "early_days": early,
            "auto_cat": cat, "auto_remark": auto_remark,
            "cat": o.get("cat") if o.get("cat") in ROW_CHOICES and o.get("cat") != "auto" else cat,
            "remark": o["remark"] if o.get("remark") is not None else auto_remark,
            "edited": bool(o),
            "name_late": (late_flag or early_flag) and not missing,
            "leave_cell": (leave or 0) >= th["leave_cell_min"] and not missing,
        }
        sections[(e["dept"], e["dept_name"])].append(row)

    depts = engine.ref()["depts"]
    out = []
    for (did, dname), rows in sorted(sections.items(), key=lambda kv: (kv[0][0] or 0)):
        heads = []
        for i, (a, b) in enumerate(months):
            wd = Counter(r["working"][i] for r in rows if not r["missing"]).most_common(1)
            heads.append({"label": a.strftime("%B"), "days": wd[0][0] if wd else 0, "from": a.isoformat(), "to": b.isoformat()})
        rows.sort(key=lambda r: r["name"].lower())
        out.append({"dept": did, "title": (depts.get(did, {}).get("name") or dname or "-").upper(), "months": heads, "rows": rows})
    centers = engine.ref()["centers"]
    return {"center": center, "center_name": centers.get(int(center), "") if center else "All stations",
            "from": d1.isoformat(), "to": d2.isoformat(), "latest": latest.isoformat(), "period": pkey,
            "thresholds": th, "sections": out, "total": sum(len(s["rows"]) for s in out)}


# ------------------------------------------------------------------ cell colours (shared by screen, Excel and PDF)
def cell_styles(row, nmonths):
    """list of (fill, text) for NAME, P.NO, Designation, months..., Check out, Attendance, On Leave, Remarks"""
    base = (CATEGORIES[row["cat"]][1], CATEGORIES[row["cat"]][2]) if row["cat"] in CATEGORIES else ("FFFFFF", "000000")
    n = 3 + nmonths + 4
    st = [base] * n
    if row["name_late"] and row["cat"] != "late":
        st[0] = (CATEGORIES["late"][1], "000000")
    if row["type"] == "contract":
        st[0] = (CATEGORIES["contract"][1], "FFFFFF")
    if row["type"] == "pbe":
        st[1] = (CATEGORIES["pbe"][1], "FFFFFF")
    for i, mm in enumerate(row["month_missing"]):
        if mm:
            st[3 + i] = (CATEGORIES["missing"][1], "FFFFFF")
    if row["leave_cell"] and row["cat"] != "leave":
        st[3 + nmonths + 2] = (CATEGORIES["leave"][1], "000000")
    return st


def _num(v):
    return "" if v in (None, 0) else v


def table_rows(section):
    nm = len(section["months"])
    head = ["NAME", "P.NO", "Designation"] + [f"{m['label']} ({m['days']})" for m in section["months"]] + \
           ["Check out\nNot Mark", "Attendance\nNot Mark", "On Leave", "Remarks"]
    body = []
    for r in section["rows"]:
        months = ["" if (v is None or mm) else v for v, mm in zip(r["months"], r["month_missing"])]
        body.append(([r["name"], r["pno"], r["title"]] + months + [_num(r["checkout"]), _num(r["notmark"]), _num(r["leave"]), r["remark"]],
                     cell_styles(r, nm)))
    return head, body


# ------------------------------------------------------------------ Excel
def to_xlsx(rep):
    from io import BytesIO
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = (rep["center_name"] or "Station")[:30]
    thin = Side(style="thin", color="9E9E9E")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    fill = lambda c: PatternFill("solid", start_color=c, end_color=c)
    nm = max((len(s["months"]) for s in rep["sections"]), default=1)
    ncol = 3 + nm + 4
    widths = [30, 10, 32] + [12] * nm + [11, 12, 10, 34]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    r = 1
    ws.cell(r, 1, f"{rep['center_name'].upper()} BIOMETRIC DATA").font = Font(name="Helvetica Neue", bold=True, size=16)
    r += 1
    ws.cell(r, 1, f"{_dlabel(rep['from'])} to {_dlabel(rep['to'])}").font = Font(name="Roboto", size=10, color="555555")
    r += 2
    for s in rep["sections"]:
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=ncol)
        c = ws.cell(r, 1, s["title"])
        c.font = Font(name="Helvetica Neue", bold=True, size=14)
        c.alignment = Alignment(horizontal="center")
        ws.row_dimensions[r].height = 22
        r += 1
        head, body = table_rows(s)
        hfills = [HEADER_FILL] * (3 + len(s["months"])) + ["FF644E", "FF644E", "88FA4E", HEADER_FILL]
        for j, (h, hf) in enumerate(zip(head, hfills), 1):
            c = ws.cell(r, j, h)
            c.font = Font(name="Roboto", bold=True, size=10, color="000000")
            c.fill = fill(hf)
            c.alignment = Alignment(wrap_text=True, vertical="top", horizontal="left")
            c.border = border
        ws.row_dimensions[r].height = 30
        r += 1
        for vals, st in body:
            for j, (v, (bg, fg)) in enumerate(zip(vals, st), 1):
                c = ws.cell(r, j, v)
                c.fill = fill(bg)
                c.border = border
                bold = j > 3
                c.font = Font(name="Roboto", size=10, bold=bold, color=fg)
                c.alignment = Alignment(wrap_text=True, vertical="top", horizontal="right" if 1 < j < len(vals) and j != 3 else "left")
            ws.row_dimensions[r].height = 30 if len(str(vals[-1])) > 34 else 18
            r += 1
        r += 2
    _legend_xlsx(ws, r, fill, border, Font, Alignment, ncol)
    ws.page_setup.orientation = "landscape"
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _legend_xlsx(ws, r, fill, border, Font, Alignment, ncol):
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=ncol)
    c = ws.cell(r, 1, "COLOR CODE")
    c.font = Font(name="Helvetica Neue", bold=True, size=14)
    c.alignment = Alignment(horizontal="center")
    r += 1
    for k in ["contract", "notmark", "missing", "checkout", "pbe", "late", "leave", "blank"]:
        lab, bg, _ = CATEGORIES[k]
        a = ws.cell(r, 1, "")
        a.fill, a.border = fill(bg), border
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=ncol)
        b = ws.cell(r, 2, lab)
        b.font, b.border = Font(name="Roboto", size=10), border
        r += 1


def _dlabel(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d.strftime('%B %Y')}"


# ------------------------------------------------------------------ PDF
_FONTS = None


def _fonts():
    global _FONTS
    if _FONTS:
        return _FONTS
    import sys
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    base = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "fonts")
    try:
        pdfmetrics.registerFont(TTFont("Roboto", os.path.join(base, "Roboto-Regular.ttf")))
        pdfmetrics.registerFont(TTFont("Roboto-Bold", os.path.join(base, "Roboto-Bold.ttf")))
        _FONTS = ("Roboto", "Roboto-Bold", "Helvetica-Bold")
    except Exception:
        _FONTS = ("Helvetica", "Helvetica-Bold", "Helvetica-Bold")
    return _FONTS


def to_pdf(rep):
    from io import BytesIO
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    reg, bold, title_font = _fonts()
    H = lambda c: colors.HexColor("#" + c)
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=14 * mm, rightMargin=14 * mm, topMargin=14 * mm, bottomMargin=16 * mm,
                            title=f"{rep['center_name']} Biometric Data", author="SmartAttend")
    width = landscape(A4)[0] - 28 * mm
    ttl = ParagraphStyle("t", fontName=title_font, fontSize=13, leading=16, alignment=1, spaceAfter=6, keepWithNext=1)
    sub = ParagraphStyle("s", fontName=reg, fontSize=8.5, leading=11, alignment=1, textColor=H("555555"))
    cell = lambda fg, b=False, al=0: ParagraphStyle("c", fontName=bold if b else reg, fontSize=8, leading=9.6, textColor=H(fg), alignment=al)
    story = [Paragraph(f"{_esc(rep['center_name']).upper()} BIOMETRIC DATA", ParagraphStyle("T", parent=ttl, fontSize=15, leading=19)),
             Paragraph(f"{_dlabel(rep['from'])} to {_dlabel(rep['to'])}", sub), Spacer(1, 8)]
    for s in rep["sections"]:
        nm = len(s["months"])
        head, body = table_rows(s)
        fixed = [0.2, 0.075, 0.19] + [min(0.06, 0.3 / max(nm, 1))] * nm + [0.072, 0.072, 0.07]
        cw = [width * f for f in fixed]
        cw.append(width - sum(cw))
        hdr = [Paragraph(_esc(h).replace("\n", "<br/>"), cell("000000", True, 0)) for i, h in enumerate(head)]
        data = [hdr]
        style = [("GRID", (0, 0), (-1, -1), 0.5, H("9E9E9E")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                 ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                 ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                 ("BACKGROUND", (0, 0), (-1, 0), H(HEADER_FILL)),
                 ("BACKGROUND", (3 + nm, 0), (4 + nm, 0), H("FF644E")), ("BACKGROUND", (5 + nm, 0), (5 + nm, 0), H("88FA4E"))]
        for ri, (vals, st) in enumerate(body, 1):
            row = []
            for j, (v, (bg, fg)) in enumerate(zip(vals, st)):
                al = 2 if j == 1 or 3 <= j < len(vals) - 1 else 0
                row.append(Paragraph(_esc(str(v)), cell(fg, j >= 3, al)))
                style.append(("BACKGROUND", (j, ri), (j, ri), H(bg)))
            data.append(row)
        t = Table(data, colWidths=cw, repeatRows=1)
        t.setStyle(TableStyle(style))
        story += [Paragraph(_esc(s["title"]), ttl), t, Spacer(1, 18)]
    # colour code
    leg = [[Paragraph("", cell("000000")), Paragraph(CATEGORIES[k][0], cell("000000"))] for k in
           ["contract", "notmark", "missing", "checkout", "pbe", "late", "leave", "blank"]]
    lt = Table(leg, colWidths=[width * 0.18, width * 0.82])
    lt.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, H("9E9E9E"))] +
                           [("BACKGROUND", (0, i), (0, i), H(CATEGORIES[k][1])) for i, k in
                            enumerate(["contract", "notmark", "missing", "checkout", "pbe", "late", "leave", "blank"])]))
    story.append(KeepTogether([Paragraph("COLOR CODE", ttl), lt]))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont(reg, 9)
        canvas.drawCentredString(landscape(A4)[0] / 2, 8 * mm, str(d.page))
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
