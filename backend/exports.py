"""Excel and PDF exports."""
import io
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

BRAND = "0F3D2E"
STATUS_FILL = {"present": "DDF2E6", "late": "FCEBC7", "absent": "F7D9D6", "leave": "DFE3FA",
               "holiday": "E9E4F5", "off": "EEF0F2", "pending": "FFFFFF"}


def xlsx(title, subtitle, columns, rows, status_col=None):
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws["A1"] = title
    ws["A1"].font = Font(size=14, bold=True, color=BRAND)
    ws["A2"] = subtitle
    ws["A2"].font = Font(size=10, color="5B6672")
    hdr = 4
    for i, c in enumerate(columns, 1):
        cell = ws.cell(row=hdr, column=i, value=c)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=BRAND)
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for r_i, row in enumerate(rows, hdr + 1):
        for c_i, v in enumerate(row, 1):
            cell = ws.cell(row=r_i, column=c_i, value=v)
            if status_col is not None and c_i - 1 == status_col and str(v).lower() in STATUS_FILL:
                cell.fill = PatternFill("solid", fgColor=STATUS_FILL[str(v).lower()])
    for i, c in enumerate(columns, 1):
        width = max([len(str(c))] + [len(str(r[i - 1])) for r in rows[:500] if i - 1 < len(r)]) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(max(width, 8), 45)
    ws.freeze_panes = ws.cell(row=hdr + 1, column=1)
    ws.auto_filter.ref = f"A{hdr}:{get_column_letter(len(columns))}{hdr + len(rows)}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf(title, subtitle, columns, rows, status_col=None, summary=None):
    buf = io.BytesIO()
    wide = len(columns) > 7
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4) if wide else A4, leftMargin=14 * mm, rightMargin=14 * mm,
                            topMargin=14 * mm, bottomMargin=14 * mm, title=title)
    ss = getSampleStyleSheet()
    h = ss["Title"].clone("h", alignment=0, fontSize=16, textColor=colors.HexColor("#" + BRAND), spaceAfter=2)
    sub = ss["Normal"].clone("s", fontSize=9, textColor=colors.HexColor("#5B6672"))
    cell = ss["Normal"].clone("c", fontSize=8, leading=10)
    story = [Paragraph(title, h), Paragraph(subtitle, sub), Spacer(1, 6)]
    if summary:
        st = Table([list(summary.keys()), [str(v) for v in summary.values()]])
        st.setStyle(TableStyle([("FONTSIZE", (0, 0), (-1, -1), 8), ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#5B6672")),
                                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"), ("FONTSIZE", (0, 1), (-1, 1), 11),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
        story += [st, Spacer(1, 8)]
    data = [columns] + [[Paragraph(str(v), cell) for v in r] for r in rows]
    t = Table(data, repeatRows=1)
    style = [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#" + BRAND)),
             ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
             ("FONTSIZE", (0, 0), (-1, 0), 8), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D5DAE0")),
             ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if status_col is not None:
        for i, r in enumerate(rows, 1):
            f = STATUS_FILL.get(str(r[status_col]).lower())
            if f:
                style.append(("BACKGROUND", (status_col, i), (status_col, i), colors.HexColor("#" + f)))
    t.setStyle(TableStyle(style))
    story.append(t)

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#8A939C"))
        canvas.drawString(14 * mm, 8 * mm, f"Generated {datetime.now().strftime('%d %b %Y %H:%M')}")
        canvas.drawRightString(d.pagesize[0] - 14 * mm, 8 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
