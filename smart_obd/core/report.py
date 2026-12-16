"""PDF diagnostic report generation (ReportLab)."""
from __future__ import annotations

import io
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

NAVY = colors.HexColor("#0f172a")
BLUE = colors.HexColor("#2563eb")
GREY = colors.HexColor("#64748b")
LIGHT = colors.HexColor("#f1f5f9")
SEV = {"High": colors.HexColor("#fecaca"), "Medium": colors.HexColor("#fde68a"), "Low": colors.HexColor("#bbf7d0"),
       "Critical": colors.HexColor("#fecaca"), "Warning": colors.HexColor("#fde68a"), "Info": colors.HexColor("#bae6fd"),
       "Urgent": colors.HexColor("#fecaca"), "Medium_": colors.HexColor("#fde68a")}


def _p(text, style) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def build_pdf(scan: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title="SMART OBD Diagnostic Report")
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=NAVY, fontSize=22, alignment=0, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=BLUE, fontSize=13, spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=8.5, leading=11)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, textColor=GREY, leading=10)
    cell = ParagraphStyle("c", parent=body, fontSize=8, leading=10)
    cellb = ParagraphStyle("cb", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)

    v, h = scan["vehicle"], scan["health"]
    ts = str(scan.get("ts", ""))[:19].replace("T", " ")
    story = [Paragraph("SMART OBD", h1),
             Paragraph("AI-Powered Vehicle Health Monitoring &amp; Diagnostic Report", small), Spacer(1, 8)]

    meta = [["Vehicle", f"{v['year']} {v['make']} {v['model']}", "Scan time", ts],
            ["VIN", v.get("vin", "-") or "-", "Odometer", f"{float(v['mileage']):,.0f} km"],
            ["Data source", scan.get("source", "-"), "Scan ID", str(scan.get("id", "-"))]]
    t = Table([[_p(c, cell) for c in r] for r in meta], colWidths=[24 * mm, 62 * mm, 24 * mm, 62 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), LIGHT), ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#e2e8f0")),
                           ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#e2e8f0")),
                           ("GRID", (0, 0), (-1, -1), 0.3, colors.white), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    story += [t, Paragraph("Vehicle health", h2)]

    hs = Table([[_p("Overall", cellb), _p("Issues", cellb), _p("Maintenance", cellb), _p("Age / Miles", cellb)],
                [f"{h['overall']:.0f}  ({h['label']})", f"{h['issues']:.0f}", f"{h['maintenance']:.0f}", f"{h['age_miles']:.0f}"]],
               colWidths=[48 * mm] * 4)
    hs.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("FONTSIZE", (0, 1), (-1, 1), 15),
                            ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                            ("TOPPADDING", (0, 1), (-1, 1), 8), ("BOTTOMPADDING", (0, 1), (-1, 1), 8),
                            ("BOX", (0, 0), (-1, -1), 0.5, GREY)]))
    story.append(hs)

    story.append(Paragraph(f"Detected fault codes ({len(scan['dtcs'])})", h2))
    if scan["dtcs"]:
        rows = [[_p(x, cellb) for x in ("Code", "Description", "Severity", "System", "Recommended first check")]]
        for d in scan["dtcs"]:
            rows.append([_p(d["code"], cell), _p(d["description"], cell), _p(d["severity"], cell),
                         _p(d["maintenance_group"], cell), _p(d["first_check"], cell)])
        t = Table(rows, colWidths=[16 * mm, 48 * mm, 16 * mm, 32 * mm, 66 * mm], repeatRows=1)
        st = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
              ("VALIGN", (0, 0), (-1, -1), "TOP")]
        for i, d in enumerate(scan["dtcs"], start=1):
            st.append(("BACKGROUND", (2, i), (2, i), SEV.get(d["severity"], LIGHT)))
        t.setStyle(TableStyle(st))
        story.append(t)
    else:
        story.append(Paragraph("No active fault codes were detected in this scan.", body))

    story.append(Paragraph("AI analysis", h2))
    summ = scan.get("summary", {})
    if summ.get("method") == "DTC rule inference":
        story.append(Paragraph(
            f"Status: <b>{escape(str(summ.get('status', '-')))}</b> &nbsp;|&nbsp; active fault codes: {summ.get('codes', len(scan['dtcs']))}"
            f" &nbsp;|&nbsp; AI findings: {len(scan['findings'])} &nbsp;|&nbsp; method: {escape(str(summ.get('method', '-')))}", body))
    else:
        story.append(Paragraph(
            f"Status: <b>{escape(str(summ.get('status', '-')))}</b> &nbsp;|&nbsp; samples analysed: {summ.get('samples', 0)}"
            f" &nbsp;|&nbsp; outliers: {summ.get('outlier_pct', 0)} % &nbsp;|&nbsp; method: {escape(str(summ.get('method', '-')))}", body))
    story.append(Spacer(1, 4))
    if scan["findings"]:
        rows = [[_p(x, cellb) for x in ("Level", "Finding", "Evidence", "Suggested action", "Conf.")]]
        for f in scan["findings"]:
            rows.append([_p(f["level"], cell), _p(f["title"], cell), _p(f["evidence"], cell),
                         _p(f["action"], cell), _p(f"{f['confidence'] * 100:.0f}%", cell)])
        t = Table(rows, colWidths=[16 * mm, 38 * mm, 46 * mm, 62 * mm, 16 * mm], repeatRows=1)
        st = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
              ("VALIGN", (0, 0), (-1, -1), "TOP")]
        for i, f in enumerate(scan["findings"], start=1):
            st.append(("BACKGROUND", (0, i), (0, i), SEV.get(f["level"], LIGHT)))
        t.setStyle(TableStyle(st))
        story.append(t)
    else:
        story.append(Paragraph("No abnormal behaviour was detected.", body))

    stats = scan.get("stats") or {}
    if stats:
        story.append(Paragraph("Parameter summary", h2))
        rows = [[_p(x, cellb) for x in ("Parameter", "Min", "Mean", "Max")]]
        for k, s in stats.items():
            rows.append([_p(k, cell), f"{s['min']:.1f}", f"{s['mean']:.1f}", f"{s['max']:.1f}"])
        t = Table(rows, colWidths=[50 * mm, 40 * mm, 40 * mm, 40 * mm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
                               ("FONTSIZE", (0, 1), (-1, -1), 8)]))
        story.append(t)

    story.append(Paragraph("Maintenance recommendations", h2))
    recs = scan.get("recs") or []
    if recs:
        rows = [[_p(x, cellb) for x in ("Priority", "Source", "Recommendation", "Action")]]
        for r in recs[:25]:
            rows.append([_p(r["priority"], cell), _p(r["source"], cell), _p(r["title"], cell), _p(r["action"], cell)])
        t = Table(rows, colWidths=[18 * mm, 28 * mm, 60 * mm, 72 * mm], repeatRows=1)
        st = [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#cbd5e1")),
              ("VALIGN", (0, 0), (-1, -1), "TOP")]
        for i, r in enumerate(recs[:25], start=1):
            st.append(("BACKGROUND", (0, i), (0, i), SEV.get(r["priority"], LIGHT)))
        t.setStyle(TableStyle(st))
        story.append(t)
    else:
        story.append(Paragraph("No maintenance actions required.", body))

    story += [Spacer(1, 14), Paragraph(
        "Disclaimer: this report is generated from generic OBD-II data and statistical analysis. It supports, "
        "but does not replace, inspection by a qualified technician. Never probe airbag (SRS) circuits.", small)]

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(16 * mm, 9 * mm, f"SMART OBD  |  generated {datetime.now():%Y-%m-%d %H:%M}")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
