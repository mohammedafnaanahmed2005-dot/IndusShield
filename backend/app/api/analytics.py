"""Analytics endpoints for SOC KPIs, Recharts 2D charts, and Plotly.js 3D visualizations."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.auth.deps import require_admin
from app.database.session import get_db
from app.models.models import (
    AuthSession,
    IncidentReport,
    LoginLocation,
    OTPVerification,
    SecurityEvent,
    TypingProfile,
    User,
)

router = APIRouter(prefix="/api/admin/analytics", tags=["Analytics"])


@router.get("/overview")
def get_soc_overview(
    department: Optional[str] = Query(default=None),
    severity: Optional[str] = Query(default=None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    employees = db.query(User).filter(User.role == "employee").all()
    if department and department != "All":
        employees = [e for e in employees if e.department == department]
    sessions = db.query(AuthSession).all()
    events = db.query(SecurityEvent).order_by(SecurityEvent.timestamp.asc()).all()
    if department and department != "All":
        events = [e for e in events if e.department == department]
    if severity and severity != "All":
        events = [e for e in events if e.severity == severity]

    incidents = db.query(IncidentReport).all()
    otps = db.query(OTPVerification).all()
    locations = db.query(LoginLocation).all()
    typing_profiles = {t.user_id: t for t in db.query(TypingProfile).filter(TypingProfile.active.is_(True)).all()}

    success_count = sum(1 for e in events if e.event_type == "LOGIN_SUCCESS")
    failed_count = sum(1 for e in events if e.event_type in ("LOGIN_FAILED", "ADMIN_LOGIN_FAILED"))
    suspicious_count = sum(1 for e in events if e.severity in ("WARNING", "HIGH"))
    critical_count = sum(1 for e in events if e.severity == "CRITICAL")
    blocked_sessions = sum(1 for s in sessions if s.status in ("suspended", "revoked"))
    active_sessions = sum(1 for s in sessions if s.status == "active")
    avg_risk = round(sum(e.risk_score for e in events) / max(len(events), 1), 1)

    # Daily trends
    daily_map = defaultdict(lambda: {"date": "", "success": 0, "failed": 0, "incidents": 0, "avg_risk": 0.0, "_sum": 0.0, "_cnt": 0})
    for e in events:
        day = e.timestamp.strftime("%m-%d") if e.timestamp else "N/A"
        bucket = daily_map[day]
        bucket["date"] = day
        if e.event_type == "LOGIN_SUCCESS":
            bucket["success"] += 1
        elif e.event_type in ("LOGIN_FAILED", "FACE_MISMATCH", "OTP_FAILURE"):
            bucket["failed"] += 1
        if e.severity in ("WARNING", "HIGH", "CRITICAL"):
            bucket["incidents"] += 1
        bucket["_sum"] += e.risk_score
        bucket["_cnt"] += 1

    daily_trends = []
    for k in sorted(daily_map.keys()):
        b = daily_map[k]
        daily_trends.append({
            "date": b["date"],
            "success": b["success"],
            "failed": b["failed"],
            "incidents": b["incidents"],
            "avg_risk": round(b["_sum"] / max(b["_cnt"], 1), 1),
        })

    # Weekly, Monthly, and Yearly user login aggregations
    weekly_map = defaultdict(int)
    monthly_map = defaultdict(int)
    yearly_map = defaultdict(int)
    for s in sessions:
        if not s.created_at:
            continue
        iso = s.created_at.isocalendar()
        weekly_map[f"{iso.year}-W{iso.week:02d}"] += 1
        monthly_map[s.created_at.strftime("%Y-%m")] += 1
        yearly_map[str(s.created_at.year)] += 1

    weekly_logins = [{"period": k, "logins": weekly_map[k]} for k in sorted(weekly_map.keys())[-12:]]
    monthly_logins = [{"period": k, "logins": monthly_map[k]} for k in sorted(monthly_map.keys())[-12:]]
    yearly_logins = [{"period": k, "logins": yearly_map[k]} for k in sorted(yearly_map.keys())]

    # Risk level distribution
    sev_counts = Counter(e.severity for e in events)
    risk_distribution = [
        {"name": "Low (INFO)", "value": sev_counts.get("INFO", 0), "color": "#10B981"},
        {"name": "Medium (WARNING)", "value": sev_counts.get("WARNING", 0), "color": "#F59E0B"},
        {"name": "High", "value": sev_counts.get("HIGH", 0), "color": "#F97316"},
        {"name": "Critical", "value": sev_counts.get("CRITICAL", 0), "color": "#EF4444"},
    ]

    # Department breakdown
    dept_counts = Counter(e.department or "Unassigned" for e in events)
    dept_stats = [
        {"department": dept, "events": cnt}
        for dept, cnt in dept_counts.most_common()
    ]

    # Incident type counts
    type_counts = Counter(e.event_type for e in events)
    event_breakdown = [{"type": k.replace("_", " "), "count": v} for k, v in type_counts.most_common()]

    # Location risk counts
    loc_counts = Counter(l.status for l in locations)
    location_stats = [
        {"status": "Normal", "count": loc_counts.get("normal", 0)},
        {"status": "Previous", "count": loc_counts.get("previous", 0)},
        {"status": "Suspicious", "count": loc_counts.get("suspicious", 0)},
        {"status": "Blocked", "count": loc_counts.get("blocked", 0)},
    ]

    # OTP stats
    otp_counts = Counter(o.status for o in otps)
    otp_stats = [
        {"status": "Verified", "count": otp_counts.get("verified", 0)},
        {"status": "Pending", "count": otp_counts.get("pending", 0)},
        {"status": "Failed", "count": otp_counts.get("failed", 0)},
        {"status": "Expired", "count": otp_counts.get("expired", 0)},
    ]

    # 3D Plotly Scatter: Face similarity (X) vs Typing anomaly (Y) vs Location anomaly (Z)
    scatter_3d = [
        {
            "face_similarity": round(float(e.face_similarity if e.face_similarity is not None else 0.85), 3),
            "typing_anomaly": round(float(e.typing_anomaly_score if e.typing_anomaly_score is not None else 15.0), 1),
            "location_anomaly": round(float(e.location_anomaly_score if e.location_anomaly_score is not None else 10.0), 1),
            "risk_score": round(float(e.risk_score), 1),
            "severity": e.severity,
            "department": e.department or "General",
            "event_type": e.event_type,
            "timestamp": e.timestamp.strftime("%m-%d %H:%M") if e.timestamp else "",
        }
        for e in events
    ]

    # 3D Employee Behaviour Analysis
    behavior_3d = []
    for e in employees:
        tp = typing_profiles.get(e.id)
        behavior_3d.append({
            "employee": e.full_name,
            "department": e.department,
            "wpm": round(tp.baseline_wpm, 1) if tp else 45.0,
            "rhythm_variance": round(tp.rhythm_variance, 1) if tp else 16.0,
            "face_confidence": round(next((fp.quality_score for fp in e.face_profiles if fp.active), 82.0), 1),
        })

    # Login & Logout history table (with ISO timestamps, date, day, login time, logout time, location, duration)
    users_map = {u.id: u for u in db.query(User).all()}
    recent_sessions = db.query(AuthSession).order_by(AuthSession.created_at.desc()).limit(40).all()
    login_logout_history = []
    for s in recent_sessions:
        u = users_map.get(s.user_id)
        login_dt = s.created_at
        if login_dt and login_dt.tzinfo is None:
            from datetime import timezone as _tz
            login_dt = login_dt.replace(tzinfo=_tz.utc)
        is_ended = s.status in ("closed", "revoked", "suspended")
        logout_dt = s.last_seen_at if is_ended else None
        if logout_dt and logout_dt.tzinfo is None:
            from datetime import timezone as _tz
            logout_dt = logout_dt.replace(tzinfo=_tz.utc)
        last_dt = s.last_seen_at
        if last_dt and last_dt.tzinfo is None:
            from datetime import timezone as _tz
            last_dt = last_dt.replace(tzinfo=_tz.utc)
        dur_mins = (
            round(max(0.0, (last_dt - login_dt).total_seconds() / 60.0), 1)
            if (login_dt and last_dt)
            else 0.0
        )
        display_status = "blocked" if s.status in ("suspended", "revoked") else s.status
        login_logout_history.append({
            "id": s.id,
            "user_name": u.full_name if u else "Unknown",
            "email": u.email if u else "",
            "employee_id": u.employee_id if u else "",
            "department": u.department if u else "",
            "date": login_dt.strftime("%Y-%m-%d") if login_dt else "",
            "day": login_dt.strftime("%A") if login_dt else "",
            "login_time": login_dt.strftime("%H:%M:%S") if login_dt else "",
            "login_iso": login_dt.isoformat() if login_dt else "",
            "logout_time": logout_dt.strftime("%H:%M:%S") if logout_dt else "Still Active",
            "logout_iso": logout_dt.isoformat() if logout_dt else None,
            "duration_minutes": dur_mins,
            "location": s.location_label or s.ip_address or "Hyderabad HQ",
            "risk_score": s.risk_score,
            "status": display_status,
            "_sort_ts": login_dt.isoformat() if login_dt else "",
        })

    # Include rejected / blocked invalid login attempts (which have no AuthSession)
    failed_events = (
        db.query(SecurityEvent)
        .filter(SecurityEvent.event_type.in_(["LOGIN_FAILED", "ADMIN_LOGIN_FAILED", "LOCATION_MISMATCH_BLOCKED"]))
        .order_by(SecurityEvent.timestamp.desc())
        .limit(20)
        .all()
    )
    for fe in failed_events:
        u = users_map.get(fe.user_id) if fe.user_id else None
        attempted_email = fe.location_label if (fe.location_label and "@" in fe.location_label) else (u.email if u else "unknown")
        ts = fe.timestamp
        status_label = "blocked" if fe.action_taken == "blocked" else "rejected"
        login_logout_history.append({
            "id": f"ev-{fe.id}",
            "user_name": u.full_name if u else "Unregistered / Invalid",
            "email": attempted_email,
            "employee_id": u.employee_id if u else "N/A",
            "department": fe.department or "External",
            "date": ts.strftime("%Y-%m-%d") if ts else "",
            "day": ts.strftime("%A") if ts else "",
            "login_time": ts.strftime("%H:%M:%S") if ts else "",
            "login_iso": ts.isoformat() if ts else "",
            "logout_time": "Denied",
            "logout_iso": None,
            "duration_minutes": 0.0,
            "location": fe.ip_address or "Unknown",
            "risk_score": fe.risk_score,
            "status": status_label,
            "_sort_ts": ts.isoformat() if ts else "",
        })

    # Logins by location chart
    loc_chart_counts = Counter((r["location"] or "Unknown").split(" (")[0] for r in login_logout_history)
    logins_by_location = [{"location": k, "logins": v} for k, v in loc_chart_counts.most_common(10)]

    login_logout_history.sort(key=lambda r: r["_sort_ts"], reverse=True)
    login_logout_history = login_logout_history[:35]

    return {
        "is_demo_data": True,
        "kpis": {
            "total_employees": len(employees),
            "active_sessions": active_sessions,
            "successful_auths": success_count,
            "failed_logins": failed_count,
            "suspicious_activities": suspicious_count,
            "blocked_sessions": blocked_sessions,
            "avg_risk_score": avg_risk,
            "critical_incidents": critical_count,
            "total_incidents": len(incidents),
            "face_mismatches": type_counts.get("FACE_MISMATCH", 0),
            "typing_anomalies": type_counts.get("TYPING_ANOMALY", 0),
        },
        "daily_trends": daily_trends,
        "weekly_logins": weekly_logins,
        "monthly_logins": monthly_logins,
        "yearly_logins": yearly_logins,
        "risk_distribution": risk_distribution,
        "dept_stats": dept_stats,
        "event_breakdown": event_breakdown,
        "location_stats": location_stats,
        "otp_stats": otp_stats,
        "scatter_3d": scatter_3d,
        "behavior_3d": behavior_3d,
        "login_logout_history": login_logout_history,
        "logins_by_location": logins_by_location,
    }
