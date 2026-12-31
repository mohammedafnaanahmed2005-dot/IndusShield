"""CSV and PDF (ReportLab) exporter for security incident reports."""
from __future__ import annotations

import csv
import io
from typing import Iterable, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.models import IncidentReport


def export_incidents_csv(incidents: Iterable[IncidentReport]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Incident Code",
        "Timestamp",
        "Employee ID",
        "Employee Name",
        "Session ID",
        "IP Address",
        "Location",
        "Incident Type",
        "Severity",
        "Risk Score",
        "Face Result",
        "Typing Anomaly",
        "OTP Status",
        "Action Taken",
        "Review Status",
        "Demo Data",
    ])
    for inc in incidents:
        writer.writerow([
            inc.incident_code,
            inc.timestamp.isoformat() if inc.timestamp else "",
            inc.employee_id_ref or "",
            inc.employee_name or "",
            inc.session_id or "",
            inc.ip_address or "",
            inc.location_label or "",
            inc.incident_type,
            inc.severity,
            inc.risk_score,
            inc.face_result or "",
            inc.typing_anomaly_score if inc.typing_anomaly_score is not None else "",
            inc.otp_status,
            inc.action_taken,
            inc.review_status,
            "YES" if inc.is_demo else "NO",
        ])
    return output.getvalue()


def export_incidents_pdf(incidents: List[IncidentReport]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph("Industrial Adaptive Authentication — Security Incident Report", styles["Title"]),
        Paragraph("Industrial Manufacturing Solutions Pvt. Ltd. • Confidential SOC Export", styles["Normal"]),
        Spacer(1, 14),
    ]

    rows = [["Code", "Employee", "Type", "Severity", "Risk", "Location", "Action Taken", "Status"]]
    for inc in incidents[:100]:
        rows.append([
            inc.incident_code,
            inc.employee_name or inc.employee_id_ref or "Unknown",
            inc.incident_type,
            inc.severity,
            f"{inc.risk_score:.1f}",
            (inc.location_label or "")[:26],
            (inc.action_taken or "")[:26],
            inc.review_status,
        ])

    table = Table(rows, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("PADDING", (0, 0), (-1, -1), 5),
    ]))
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()
