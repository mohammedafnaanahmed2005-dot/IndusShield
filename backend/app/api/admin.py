"""Administrator endpoints: employee registration, management, face enrollment, sessions, audit logs."""
from __future__ import annotations

import base64
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.auth.deps import require_admin, write_audit_log
from app.core.encryption import encrypt_embedding
from app.core.security import hash_password
from app.database.session import get_db
from app.face_recognition.engine import face_engine
from app.location.provider import resolve_city
from app.models.models import (
    AdminNotification,
    AuditLog,
    AuthSession,
    EmployeeTask,
    FaceProfile,
    IncidentReport,
    LoginLocation,
    MaintenanceRequest,
    OTPVerification,
    SecurityEvent,
    TrustedDevice,
    TypingProfile,
    User,
)
from app.schemas.schemas import (
    EmployeeCreateRequest,
    EmployeeStatusUpdate,
    EmployeeUpdateRequest,
    FaceImageRequest,
)

router = APIRouter(prefix="/api/admin", tags=["Administrator"])


def _serialize_employee(u: User) -> dict:
    active_fp = next((f for f in u.face_profiles if f.active), None)
    active_tp = next((t for t in u.typing_profiles if t.active), None)
    expected_secs = None
    registered_city = "Hyderabad"
    if active_tp and isinstance(active_tp.scaler_params, dict):
        expected_secs = active_tp.scaler_params.get("expected_typing_seconds")
        registered_city = active_tp.scaler_params.get("city") or "Hyderabad"
    return {
        "id": u.id,
        "employee_id": u.employee_id,
        "full_name": u.full_name,
        "email": u.email,
        "department": u.department,
        "designation": u.designation,
        "city": registered_city,
        "status": u.status,
        "biometric_consent": u.biometric_consent,
        "has_face_profile": active_fp is not None,
        "face_method": active_fp.enrollment_method if active_fp else None,
        "face_quality": active_fp.quality_score if active_fp else None,
        "has_typing_profile": active_tp is not None,
        "baseline_wpm": active_tp.baseline_wpm if active_tp else None,
        "expected_typing_seconds": expected_secs if expected_secs is not None else 15.0,
        "is_demo": u.is_demo,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


@router.get("/employees")
def list_employees(
    search: Optional[str] = None,
    department: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(User).filter(User.role == "employee")
    if search:
        like = f"%{search}%"
        q = q.filter(or_(User.full_name.ilike(like), User.email.ilike(like), User.employee_id.ilike(like)))
    if department and department != "All":
        q = q.filter(User.department == department)
    if status_filter and status_filter != "All":
        q = q.filter(User.status == status_filter)
    total = q.count()
    items = q.order_by(User.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [_serialize_employee(u) for u in items],
    }


@router.post("/employees", status_code=status.HTTP_201_CREATED)
def create_employee(
    payload: EmployeeCreateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    clean_email = payload.email.strip().lower()
    if db.query(User).filter(func.lower(User.email) == clean_email).first():
        raise HTTPException(status_code=400, detail="An employee with this email already exists.")
    if db.query(User).filter(User.employee_id == payload.employee_id.strip()).first():
        raise HTTPException(status_code=400, detail="An employee with this Employee ID already exists.")

    emp = User(
        employee_id=payload.employee_id.strip(),
        full_name=payload.full_name.strip(),
        email=clean_email,
        password_hash=hash_password(payload.password),
        role="employee",
        department=payload.department,
        designation=payload.designation,
        status="active",
        biometric_consent=payload.biometric_consent,
        consent_timestamp=datetime.now(timezone.utc) if payload.biometric_consent else None,
        is_demo=False,
    )
    db.add(emp)
    db.flush()

    # Create employee-specific typing baseline using admin-provided WPM & expected seconds
    target_wpm = float(payload.baseline_wpm or 45.0)
    target_secs = float(payload.expected_typing_seconds or 15.0)
    geo = resolve_city(payload.city)
    avg_iki = round(max(40.0, min(600.0, 12000.0 / max(target_wpm * 2.0, 10.0))), 1)
    avg_hold = round(max(35.0, avg_iki * 0.78), 1)
    tp = TypingProfile(
        user_id=emp.id,
        baseline_wpm=target_wpm,
        avg_hold_ms=avg_hold,
        avg_inter_key_ms=avg_iki,
        rhythm_variance=16.0,
        avg_pause_ms=300.0,
        sample_count=1,
        samples_json=[{
            "wpm": target_wpm,
            "avg_hold_ms": avg_hold,
            "avg_inter_key_ms": avg_iki,
            "rhythm_variance": 16.0,
            "avg_pause_ms": 300.0,
        }],
        scaler_params={
            "expected_typing_seconds": target_secs,
            "city": geo["city"],
        },
        active=True,
    )
    db.add(tp)

    # Pin employee's registered city on the Admin Location Intelligence map immediately
    db.add(LoginLocation(
        user_id=emp.id,
        ip_address="Registered",
        city=geo["city"],
        region=geo["region"],
        country=geo["country"],
        location_label=f"Registered City: {geo['city']} ({emp.employee_id})",
        latitude=geo["latitude"],
        longitude=geo["longitude"],
        distance_km=0.0,
        risk_score=0.0,
        status="normal",
        provider="admin_registration",
        is_impossible_travel=False,
        is_demo=False,
    ))

    db.commit()
    db.refresh(emp)
    write_audit_log(db, admin, "EMPLOYEE_CREATED", "user", emp.id, {
        "employee_id": emp.employee_id,
        "city": geo["city"],
        "baseline_wpm": target_wpm,
        "expected_typing_seconds": target_secs,
    })
    return _serialize_employee(emp)


@router.put("/employees/{user_id}")
def update_employee(
    user_id: str,
    payload: EmployeeUpdateRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    emp = db.query(User).filter(User.id == user_id, User.role == "employee").first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    if payload.full_name is not None:
        emp.full_name = payload.full_name.strip()
    if payload.department is not None:
        emp.department = payload.department
    if payload.designation is not None:
        emp.designation = payload.designation
    if payload.biometric_consent is not None:
        emp.biometric_consent = payload.biometric_consent
        if payload.biometric_consent and not emp.consent_timestamp:
            emp.consent_timestamp = datetime.now(timezone.utc)
    if payload.baseline_wpm is not None or payload.expected_typing_seconds is not None:
        tp = db.query(TypingProfile).filter(TypingProfile.user_id == emp.id, TypingProfile.active.is_(True)).first()
        if tp:
            if payload.baseline_wpm is not None:
                tp.baseline_wpm = float(payload.baseline_wpm)
            params = dict(tp.scaler_params or {})
            if payload.expected_typing_seconds is not None:
                params["expected_typing_seconds"] = float(payload.expected_typing_seconds)
            tp.scaler_params = params
    db.commit()
    db.refresh(emp)
    write_audit_log(db, admin, "EMPLOYEE_UPDATED", "user", emp.id)
    return _serialize_employee(emp)


@router.patch("/employees/{user_id}/status")
def update_employee_status(
    user_id: str,
    payload: EmployeeStatusUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    emp = db.query(User).filter(User.id == user_id, User.role == "employee").first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    emp.status = payload.status
    if payload.status != "active":
        # Revoke active sessions immediately
        db.query(AuthSession).filter(AuthSession.user_id == emp.id, AuthSession.status == "active").update(
            {"status": "revoked", "monitoring_active": False}
        )
    db.commit()
    write_audit_log(db, admin, "EMPLOYEE_STATUS_CHANGED", "user", emp.id, {"status": payload.status})
    return {"ok": True, "id": emp.id, "status": emp.status}


@router.post("/employees/{user_id}/face/enroll")
def enroll_face_webcam(
    user_id: str,
    payload: FaceImageRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    emp = db.query(User).filter(User.id == user_id, User.role == "employee").first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    if not payload.consent_confirmed and not emp.biometric_consent:
        raise HTTPException(status_code=400, detail="Biometric enrollment consent is required before storing face templates.")

    result = face_engine.enroll_from_image(payload.image_base64)
    if not result["ok"]:
        raise HTTPException(status_code=422, detail=result["error"])

    db.query(FaceProfile).filter(FaceProfile.user_id == emp.id).update({"active": False})
    profile = FaceProfile(
        user_id=emp.id,
        encrypted_embedding=encrypt_embedding(result["embedding"]),
        model_version=result["model_version"],
        enrollment_method=payload.method or "webcam",
        quality_score=result["quality"]["quality_score"],
        liveness_verified=result["liveness"]["is_live"],
        active=True,
    )
    emp.biometric_consent = True
    emp.consent_timestamp = emp.consent_timestamp or datetime.now(timezone.utc)
    db.add(profile)
    db.commit()
    write_audit_log(db, admin, "FACE_ENROLLED", "face_profile", profile.id, {"method": profile.enrollment_method, "quality": profile.quality_score})
    return {
        "ok": True,
        "profile_id": profile.id,
        "quality": result["quality"],
        "liveness": result["liveness"],
        "model_version": result["model_version"],
    }


@router.post("/employees/{user_id}/face/upload")
async def enroll_face_upload(
    user_id: str,
    file: UploadFile = File(...),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    if file.content_type not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(status_code=400, detail="Only JPEG, PNG, or WebP images are allowed.")
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Image exceeds 5 MB maximum size.")
    b64 = base64.b64encode(data).decode("utf-8")
    return enroll_face_webcam(
        user_id=user_id,
        payload=FaceImageRequest(image_base64=b64, method="upload", consent_confirmed=True),
        admin=admin,
        db=db,
    )


@router.delete("/employees/{user_id}/face")
def delete_face_template(
    user_id: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    emp = db.query(User).filter(User.id == user_id, User.role == "employee").first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")
    count = db.query(FaceProfile).filter(FaceProfile.user_id == emp.id).delete()
    db.query(TypingProfile).filter(TypingProfile.user_id == emp.id).delete()
    emp.biometric_consent = False
    db.commit()
    write_audit_log(db, admin, "BIOMETRIC_DATA_DELETED", "user", emp.id, {"deleted_face_profiles": count})
    return {"ok": True, "deleted_face_profiles": count}


@router.delete("/employees/{user_id}")
def delete_employee_permanently(
    user_id: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Permanently delete an employee and all their associated sessions, biometrics, and tasks."""
    emp = db.query(User).filter(User.id == user_id, User.role == "employee").first()
    if not emp:
        raise HTTPException(status_code=404, detail="Employee not found.")

    emp_email = emp.email
    emp_code = emp.employee_id

    db.query(OTPVerification).filter(OTPVerification.user_id == emp.id).delete()
    db.query(EmployeeTask).filter(EmployeeTask.assigned_to == emp.id).delete()
    db.query(LoginLocation).filter(LoginLocation.user_id == emp.id).delete()
    db.query(MaintenanceRequest).filter(MaintenanceRequest.reported_by == emp.id).update({"reported_by": None})
    db.query(SecurityEvent).filter(SecurityEvent.user_id == emp.id).update({"user_id": None})
    db.query(IncidentReport).filter(IncidentReport.user_id == emp.id).update({"user_id": None})
    db.query(AuditLog).filter(AuditLog.actor_id == emp.id).update({"actor_id": None})
    db.query(FaceProfile).filter(FaceProfile.user_id == emp.id).delete()
    db.query(TypingProfile).filter(TypingProfile.user_id == emp.id).delete()
    db.query(TrustedDevice).filter(TrustedDevice.user_id == emp.id).delete()
    db.query(AuthSession).filter(AuthSession.user_id == emp.id).delete()

    db.delete(emp)
    db.commit()
    write_audit_log(db, admin, "EMPLOYEE_DELETED_PERMANENTLY", "user", user_id, {"email": emp_email, "employee_id": emp_code})
    return {"ok": True, "deleted_user_id": user_id, "email": emp_email}


@router.get("/sessions")
def list_sessions(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(AuthSession).order_by(AuthSession.last_seen_at.desc()).limit(50).all()
    users_map = {u.id: u for u in db.query(User).all()}
    return [
        {
            "id": s.id,
            "user_id": s.user_id,
            "employee_id": users_map[s.user_id].employee_id if s.user_id in users_map else None,
            "full_name": users_map[s.user_id].full_name if s.user_id in users_map else "Unknown",
            "department": users_map[s.user_id].department if s.user_id in users_map else None,
            "status": s.status,
            "risk_score": s.risk_score,
            "risk_level": s.risk_level,
            "face_verified": s.face_verified,
            "typing_verified": s.typing_verified,
            "location_label": s.location_label,
            "ip_address": s.ip_address,
            "login_time": s.created_at.isoformat() if s.created_at else None,
            "logout_time": s.last_seen_at.isoformat() if (s.status in ("closed", "revoked", "suspended") and s.last_seen_at) else None,
            "duration_minutes": round(max(0.0, ((s.last_seen_at - s.created_at).total_seconds() / 60.0)), 1) if (s.created_at and s.last_seen_at) else 0.0,
            "last_seen_at": s.last_seen_at.isoformat() if s.last_seen_at else None,
        }
        for s in rows
    ]


@router.post("/sessions/{session_id}/revoke")
def revoke_session(session_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    sess = db.query(AuthSession).filter(AuthSession.id == session_id).first()
    if not sess:
        raise HTTPException(status_code=404, detail="Session not found.")
    sess.status = "revoked"
    sess.monitoring_active = False
    sess.refresh_token_hash = None
    db.commit()
    write_audit_log(db, admin, "SESSION_REVOKED", "session", session_id)
    return {"ok": True, "session_id": session_id, "status": "revoked"}


@router.get("/notifications")
def list_notifications(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(AdminNotification).order_by(AdminNotification.created_at.desc()).limit(30).all()
    return [
        {
            "id": n.id,
            "title": n.title,
            "message": n.message,
            "severity": n.severity,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat() if n.created_at else None,
        }
        for n in rows
    ]


@router.patch("/notifications/{notif_id}/read")
def mark_notification_read(notif_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    n = db.query(AdminNotification).filter(AdminNotification.id == notif_id).first()
    if n:
        n.is_read = True
        db.commit()
    return {"ok": True}


@router.get("/audit-logs")
def list_audit_logs(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(AuditLog).order_by(AuditLog.timestamp.desc()).limit(80).all()
    return [
        {
            "id": a.id,
            "actor_role": a.actor_role,
            "action": a.action,
            "resource_type": a.resource_type,
            "resource_id": a.resource_id,
            "details": a.details,
            "timestamp": a.timestamp.isoformat() if a.timestamp else None,
        }
        for a in rows
    ]
