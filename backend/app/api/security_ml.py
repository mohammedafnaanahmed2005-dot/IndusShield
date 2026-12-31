"""Vision, Typing Behaviour, Risk Engine, Email OTP, Location Intelligence, & Security Incident APIs."""
from __future__ import annotations

import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_admin, write_audit_log
from app.behavior.typing_engine import typing_engine
from app.core.config import settings
from app.core.encryption import decrypt_embedding
from app.core.rate_limit import rate_limiter
from app.core.security import generate_otp_code, hash_otp, verify_otp_hash
from app.database.session import get_db
from app.face_recognition.engine import decode_base64_image, face_engine
from app.location.provider import DEMO_LOCATIONS, location_service
from app.models.models import (
    AdminNotification,
    AuthSession,
    FaceProfile,
    IncidentReport,
    LoginLocation,
    OTPVerification,
    SecurityEvent,
    TypingProfile,
    User,
)
from app.notifications.otp_service import send_admin_alert_email, send_otp_email
from app.reports.exporter import export_incidents_csv, export_incidents_pdf
from app.risk_engine.engine import evaluate_risk
from app.schemas.schemas import (
    EventReviewRequest,
    FaceImageRequest,
    LocationLookupRequest,
    OTPSendRequest,
    OTPTimeoutRequest,
    OTPVerifyRequest,
    RiskEvaluateRequest,
    TypingAnalyzeRequest,
    TypingCalibrateRequest,
)
from app.websocket.manager import ws_manager
from app.yolo_detection.detector import yolo_detector

router = APIRouter(tags=["AI Security Intelligence"])


def _create_incident(
    db: Session,
    event: SecurityEvent,
    user: Optional[User],
    face_result: str,
    otp_status: str,
    action_taken: str,
) -> IncidentReport:
    code = f"INC-{datetime.now(timezone.utc).strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"
    inc = IncidentReport(
        incident_code=code,
        event_id=event.id,
        user_id=user.id if user else None,
        employee_id_ref=user.employee_id if user else None,
        employee_name=user.full_name if user else "Unknown",
        session_id=event.session_id,
        ip_address=event.ip_address,
        location_label=event.location_label,
        face_result=face_result,
        typing_anomaly_score=event.typing_anomaly_score,
        risk_score=event.risk_score,
        otp_status=otp_status,
        incident_type=event.event_type,
        severity=event.severity,
        action_taken=action_taken,
        review_status="open",
        is_demo=event.is_demo,
    )
    db.add(inc)
    db.add(AdminNotification(
        event_id=event.id,
        title=f"{event.severity}: {event.event_type.replace('_', ' ')}",
        message=event.description,
        severity=event.severity,
    ))
    return inc


# ---------------- VISION / LIVE PREVIEW + FACE + YOLO ----------------
@router.post("/api/vision/detect-preview")
def vision_detect_preview(payload: FaceImageRequest):
    """Lightweight unauthenticated live face, eye & iris box detector for the login camera preview.

    Does NOT perform identity matching, does NOT access user embeddings, and stores nothing.
    """
    return face_engine.fast_preview(payload.image_base64)


@router.post("/api/vision/verify")
async def vision_verify(
    payload: FaceImageRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_uid = payload.user_id if (user.role == "admin" and payload.user_id) else user.id
    target_user = db.query(User).filter(User.id == target_uid).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found.")

    fp = (
        db.query(FaceProfile)
        .filter(FaceProfile.user_id == target_user.id, FaceProfile.active.is_(True))
        .order_by(FaceProfile.created_at.desc())
        .first()
    )
    if not fp:
        return {
            "verified": False,
            "status": "not_enrolled",
            "message": "No face template enrolled yet. Please enroll via Admin Employee Management.",
            "yolo": None,
        }

    ref_emb = decrypt_embedding(fp.encrypted_embedding)
    face_result = face_engine.verify_against_embedding(
        payload.image_base64,
        ref_emb,
        profile_version=fp.model_version,
    )

    yolo_result = None
    if payload.run_yolo:
        try:
            img = decode_base64_image(payload.image_base64)
            yolo_result = yolo_detector.detect(img)
        except Exception:
            yolo_result = None

    multiple = face_result.get("multiple_people", False) or bool(yolo_result and yolo_result.get("multiple_people"))

    sess = db.query(AuthSession).filter(AuthSession.id == payload.session_id).first() if payload.session_id else None
    if sess:
        sess.face_verified = bool(face_result["verified"] and not multiple)

    requires_otp_30s = False
    if multiple or face_result["status"] in ("mismatch", "no_face"):
        risk = evaluate_risk(
            face_similarity=face_result.get("similarity", 0.0),
            face_mismatch_confirmed=(face_result["status"] == "mismatch"),
            multiple_people_detected=multiple,
            camera_interrupted=(face_result["status"] == "no_face"),
        )
        ev = SecurityEvent(
            user_id=target_user.id,
            session_id=sess.id if sess else None,
            event_type="MULTIPLE_PEOPLE" if multiple else ("FACE_MISMATCH" if face_result["status"] == "mismatch" else "CAMERA_INTERRUPTED"),
            severity="CRITICAL" if risk["risk_level"] == "CRITICAL" else ("HIGH" if risk["risk_level"] == "HIGH" else "WARNING"),
            risk_score=risk["risk_score"],
            face_similarity=face_result.get("similarity"),
            ip_address=sess.ip_address if sess else None,
            location_label=sess.location_label if sess else None,
            department=target_user.department,
            description=face_result["message"],
            explanation=risk["explanation"],
            action_taken="session_blocked" if face_result["status"] == "mismatch" else risk["action"],
        )
        db.add(ev)
        db.flush()
        if sess:
            sess.risk_score = risk["risk_score"]
            sess.risk_level = risk["risk_level"]
            if face_result["status"] == "mismatch":
                # Keep session in pending_mfa for the 30-second OTP challenge; block if failed/expired
                sess.status = "pending_mfa"
        if ev.severity in ("HIGH", "CRITICAL"):
            _create_incident(db, ev, target_user, face_result["status"], "blocked_by_face_mismatch" if face_result["status"] == "mismatch" else "pending", ev.action_taken or risk["action"])
            send_admin_alert_email(f"{ev.event_type} — {target_user.full_name}", risk["explanation"])
        db.commit()
        await ws_manager.broadcast_admin_alert({
            "type": "SECURITY_ALERT",
            "event_type": ev.event_type,
            "severity": ev.severity,
            "employee": target_user.full_name,
            "risk_score": risk["risk_score"],
            "message": ev.description,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
    elif sess:
        sess.status = "pending_mfa"
        db.commit()

    return {
        **face_result,
        "multiple_people": multiple,
        "requires_otp": face_result["status"] == "match",
        "otp_expires_in_seconds": 30 if face_result["status"] == "match" else None,
        "ip_address": sess.ip_address if sess else None,
        "location_label": sess.location_label if sess else None,
        "yolo": yolo_result,
    }


# ---------------- TYPING BEHAVIOUR ----------------
@router.post("/api/behavior/typing/calibrate")
def typing_calibrate(
    payload: TypingCalibrateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_uid = payload.user_id if (user.role == "admin" and payload.user_id) else user.id
    samples = [s.model_dump() for s in payload.samples]
    baseline = typing_engine.compute_baseline(samples)

    db.query(TypingProfile).filter(TypingProfile.user_id == target_uid).update({"active": False})
    tp = TypingProfile(user_id=target_uid, active=True, **baseline)
    db.add(tp)
    db.commit()
    db.refresh(tp)
    return {
        "ok": True,
        "profile_id": tp.id,
        "baseline_wpm": tp.baseline_wpm,
        "avg_hold_ms": tp.avg_hold_ms,
        "avg_inter_key_ms": tp.avg_inter_key_ms,
        "rhythm_variance": tp.rhythm_variance,
        "sample_count": tp.sample_count,
    }


@router.post("/api/behavior/typing/analyze")
async def typing_analyze(
    payload: TypingAnalyzeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_uid = payload.user_id if (user.role == "admin" and payload.user_id) else user.id
    tp = (
        db.query(TypingProfile)
        .filter(TypingProfile.user_id == target_uid, TypingProfile.active.is_(True))
        .order_by(TypingProfile.updated_at.desc())
        .first()
    )
    baseline = {
        "baseline_wpm": tp.baseline_wpm if tp else 45.0,
        "avg_hold_ms": tp.avg_hold_ms if tp else 95.0,
        "avg_inter_key_ms": tp.avg_inter_key_ms if tp else 120.0,
        "rhythm_variance": tp.rhythm_variance if tp else 18.0,
        "avg_pause_ms": tp.avg_pause_ms if tp else 350.0,
        "samples_json": tp.samples_json if tp else [],
    }
    expected_seconds = 15.0
    if tp and isinstance(tp.scaler_params, dict):
        expected_seconds = float(tp.scaler_params.get("expected_typing_seconds") or 15.0)
    res = typing_engine.analyze(payload.sample.model_dump(), baseline)
    res["expected_typing_seconds"] = expected_seconds
    actual_secs = payload.sample.duration_seconds
    if actual_secs is not None:
        res["actual_typing_seconds"] = round(actual_secs, 2)
        # Only flag if user took far longer than admin's allowed time (never punish fast valid typing or autofill)
        if actual_secs > expected_seconds * 2.5:
            res["is_anomaly"] = True
            res["anomaly_score"] = round(min(100.0, max(res["anomaly_score"], 58.0)), 1)
            res["explanation"] = f"{res['explanation']}; Typing time {actual_secs:.1f}s exceeded allowed limit ({expected_seconds:.1f}s)."
        else:
            res["is_anomaly"] = False
            res["anomaly_score"] = round(min(res["anomaly_score"], 22.0), 1)
            res["explanation"] = f"Typing completed within admin limit ({actual_secs:.1f}s / {expected_seconds:.1f}s)."

    sess = db.query(AuthSession).filter(AuthSession.id == payload.session_id).first() if payload.session_id else None
    if sess:
        sess.typing_verified = not res["is_anomaly"]
        if res["is_anomaly"]:
            ev = SecurityEvent(
                user_id=target_uid,
                session_id=sess.id,
                event_type="TYPING_ANOMALY",
                severity="WARNING",
                risk_score=max(sess.risk_score, res["anomaly_score"] * 0.8),
                typing_anomaly_score=res["anomaly_score"],
                department=user.department,
                description=f"Typing behavioural anomaly detected: {res['explanation']}",
                explanation=res["explanation"],
                action_taken="require_email_otp",
            )
            db.add(ev)
            await ws_manager.broadcast_admin_alert({
                "type": "SECURITY_ALERT",
                "event_type": "TYPING_ANOMALY",
                "severity": "WARNING",
                "employee": user.full_name,
                "risk_score": res["anomaly_score"],
                "message": res["explanation"],
                "timestamp": datetime.now(timezone.utc).isoformat(),
            })
        db.commit()

    return res


# ---------------- ADAPTIVE RISK ENGINE ----------------
@router.post("/api/risk/evaluate")
async def risk_evaluate(
    payload: RiskEvaluateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = evaluate_risk(
        face_similarity=payload.face_similarity,
        face_mismatch_confirmed=payload.face_mismatch_confirmed,
        multiple_people_detected=payload.multiple_people_detected,
        camera_interrupted=payload.camera_interrupted,
        typing_anomaly_score=payload.typing_anomaly_score,
        device_anomaly_score=payload.device_anomaly_score,
        location_anomaly_score=payload.location_anomaly_score,
        session_behavior_score=payload.session_behavior_score,
    )
    if payload.session_id:
        sess = db.query(AuthSession).filter(AuthSession.id == payload.session_id).first()
        if sess:
            sess.risk_score = result["risk_score"]
            sess.risk_level = result["risk_level"]
            if result["risk_level"] == "CRITICAL":
                sess.status = "suspended"
                sess.monitoring_active = False
                sess.refresh_token_hash = None
            elif result["risk_level"] == "HIGH":
                sess.status = "restricted"
            db.commit()
    return result


# ---------------- EMAIL OTP ----------------
@router.post("/api/security/otp/send")
def otp_send(
    payload: OTPSendRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"otp_send:{user.id}", max_requests=30, window_seconds=300)
    code = generate_otp_code(6)
    salt = secrets.token_hex(16)
    otp_hash = hash_otp(code, salt)
    now = datetime.now(timezone.utc)
    ttl = int(payload.expires_in_seconds or 30)
    channel = send_otp_email(user.email, user.full_name, code)

    otp = OTPVerification(
        user_id=user.id,
        session_id=payload.session_id,
        otp_hash=otp_hash,
        salt=salt,
        purpose=payload.purpose,
        status="pending",
        delivery_channel=channel,
        expires_at=now + timedelta(seconds=ttl),
    )
    db.add(otp)
    db.commit()
    db.refresh(otp)

    resp = {
        "ok": True,
        "otp_id": otp.id,
        "purpose": otp.purpose,
        "delivery_channel": otp.delivery_channel,
        "expires_in_seconds": ttl,
        "message": f"A 6-digit verification code was issued to {user.email}. Valid for {ttl} seconds.",
    }
    # Provide sandbox code ONLY for legitimate login_otp (NEVER for unidentified user challenges)
    if channel == "smtp_sandbox" and settings.APP_ENV == "development" and payload.purpose != "unidentified_face_challenge":
        resp["sandbox_otp"] = code
    return resp


@router.post("/api/security/otp/timeout")
async def otp_timeout_block(
    payload: OTPTimeoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Immediately block/suspend the session when the 30-second OTP timer expires."""
    if payload.otp_id:
        otp = db.query(OTPVerification).filter(OTPVerification.id == payload.otp_id).first()
        if otp and otp.status == "pending":
            otp.status = "expired"
    sess = db.query(AuthSession).filter(AuthSession.id == payload.session_id).first() if payload.session_id else None
    if sess:
        sess.status = "suspended"
        sess.monitoring_active = False
        sess.refresh_token_hash = None
        sess.risk_score = 98.0
        sess.risk_level = "CRITICAL"
    ev = SecurityEvent(
        user_id=user.id,
        session_id=sess.id if sess else None,
        event_type="UNIDENTIFIED_FACE_OTP_TIMEOUT",
        severity="CRITICAL",
        risk_score=98.0,
        department=user.department,
        description=f"Unidentified face user ({payload.email or user.email}) failed to verify OTP within 30 seconds. Account session BLOCKED.",
        explanation="Hard security rule: OTP challenge expired without verification after unidentified face detection.",
        action_taken="session_blocked",
    )
    db.add(ev)
    db.flush()
    _create_incident(db, ev, user, "unidentified", "timeout_blocked", "session_blocked")
    db.commit()
    await ws_manager.broadcast_admin_alert({
        "type": "SECURITY_ALERT",
        "event_type": "UNIDENTIFIED_FACE_OTP_TIMEOUT",
        "severity": "CRITICAL",
        "employee": f"{user.full_name} ({payload.email or user.email})",
        "risk_score": 98.0,
        "message": ev.description,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    })
    return {
        "ok": True,
        "blocked": True,
        "email": payload.email or user.email,
        "message": f"Session blocked: Unidentified face ({payload.email or user.email}) failed to verify OTP within 30 seconds.",
    }


@router.post("/api/security/otp/verify")
async def otp_verify(
    payload: OTPVerifyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"otp_verify:{user.id}", max_requests=10, window_seconds=300)
    q = db.query(OTPVerification).filter(OTPVerification.user_id == user.id, OTPVerification.status == "pending")
    if payload.otp_id:
        q = q.filter(OTPVerification.id == payload.otp_id)
    otp = q.order_by(OTPVerification.created_at.desc()).first()
    if not otp:
        raise HTTPException(status_code=404, detail="No pending OTP challenge found.")

    is_face_challenge = otp.purpose == "unidentified_face_challenge"
    exp = otp.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        otp.status = "expired"
        if is_face_challenge:
            sess = db.query(AuthSession).filter(AuthSession.id == (payload.session_id or otp.session_id)).first()
            if sess:
                sess.status = "suspended"
                sess.monitoring_active = False
                sess.refresh_token_hash = None
        db.commit()
        raise HTTPException(status_code=403 if is_face_challenge else 400, detail="OTP expired (30s limit). Session blocked.")

    otp.attempts += 1
    if not verify_otp_hash(payload.code.strip(), otp.salt, otp.otp_hash):
        otp.status = "failed"
        sess = db.query(AuthSession).filter(AuthSession.id == (payload.session_id or otp.session_id)).first()
        if sess:
            sess.status = "revoked"
            sess.monitoring_active = False
            sess.refresh_token_hash = None
        ev = SecurityEvent(
            user_id=user.id,
            session_id=otp.session_id,
            event_type="OTP_FAILURE",
            severity="HIGH",
            risk_score=85.0,
            department=user.department,
            description="Invalid OTP submitted; access blocked and session revoked.",
            action_taken="session_revoked",
        )
        db.add(ev)
        db.flush()
        _create_incident(db, ev, user, "verified", "failed", "session_revoked")
        await ws_manager.broadcast_admin_alert({
            "type": "SECURITY_ALERT",
            "event_type": "OTP_FAILURE",
            "severity": "HIGH",
            "employee": user.full_name,
            "risk_score": 85.0,
            "message": ev.description,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        })
        db.commit()
        raise HTTPException(status_code=401, detail="Invalid OTP code. Access blocked.")

    otp.status = "verified"
    otp.verified_at = datetime.now(timezone.utc)
    sess = db.query(AuthSession).filter(AuthSession.id == (payload.session_id or otp.session_id)).first()
    if sess:
        if sess.status == "suspended":
            db.commit()
            raise HTTPException(
                status_code=403,
                detail="Session is suspended due to a confirmed identity mismatch.",
            )
        sess.otp_verified = True
        sess.status = "active"
    db.commit()
    return {
        "ok": True,
        "status": "verified",
        "restricted_access": False,
        "message": "OTP verified successfully. Access granted.",
    }


# ---------------- LOCATION INTELLIGENCE ----------------
@router.post("/api/location/lookup")
def lookup_location(
    payload: LocationLookupRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    prev = (
        db.query(LoginLocation)
        .filter(LoginLocation.user_id == (payload.user_id or user.id))
        .order_by(LoginLocation.timestamp.desc())
        .first()
    )
    res = location_service.lookup(
        ip_address=payload.ip_address,
        demo_preset=payload.demo_preset,
        prev_lat=prev.latitude if prev else None,
        prev_lon=prev.longitude if prev else None,
    )
    return {**res, "available_presets": list(DEMO_LOCATIONS.keys())}


@router.get("/api/admin/locations/map")
def get_locations_map(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(LoginLocation).order_by(LoginLocation.timestamp.desc()).limit(100).all()
    users_map = {u.id: u for u in db.query(User).all()}
    return {
        "provider": settings.LOCATION_PROVIDER,
        "fortiguard_configured": bool(settings.FORTIGUARD_API_KEY and settings.FORTIGUARD_API_URL),
        "is_demo_mode": True,
        "markers": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "employee_name": users_map[r.user_id].full_name if r.user_id in users_map else "Unknown",
                "employee_id": users_map[r.user_id].employee_id if r.user_id in users_map else None,
                "department": users_map[r.user_id].department if r.user_id in users_map else None,
                "ip_address": r.ip_address,
                "city": r.city,
                "country": r.country,
                "location_label": r.location_label,
                "latitude": r.latitude,
                "longitude": r.longitude,
                "distance_km": r.distance_km,
                "risk_score": r.risk_score,
                "status": r.status,
                "is_impossible_travel": r.is_impossible_travel,
                "is_demo": r.is_demo,
                "timestamp": r.timestamp.isoformat() if r.timestamp else None,
            }
            for r in rows
        ],
    }


@router.get("/api/admin/locations/history/{user_id}")
def get_user_location_history(user_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(LoginLocation)
        .filter(LoginLocation.user_id == user_id)
        .order_by(LoginLocation.timestamp.desc())
        .limit(40)
        .all()
    )
    return [
        {
            "id": r.id,
            "location_label": r.location_label,
            "ip_address": r.ip_address,
            "latitude": r.latitude,
            "longitude": r.longitude,
            "distance_km": r.distance_km,
            "risk_score": r.risk_score,
            "status": r.status,
            "is_demo": r.is_demo,
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        }
        for r in rows
    ]


@router.get("/api/admin/locations/suspicious")
def get_suspicious_locations(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = (
        db.query(LoginLocation)
        .filter(LoginLocation.status.in_(["suspicious", "blocked"]))
        .order_by(LoginLocation.timestamp.desc())
        .limit(50)
        .all()
    )
    return [
        {
            "id": r.id,
            "ip_address": r.ip_address,
            "location_label": r.location_label,
            "risk_score": r.risk_score,
            "status": r.status,
            "is_impossible_travel": r.is_impossible_travel,
            "distance_km": r.distance_km,
            "timestamp": r.timestamp.isoformat() if r.timestamp else None,
        }
        for r in rows
    ]


# ---------------- SECURITY EVENTS & INCIDENT REPORTS ----------------
@router.get("/api/admin/security/events")
def list_security_events(
    severity: Optional[str] = None,
    event_type: Optional[str] = None,
    department: Optional[str] = None,
    limit: int = Query(default=100, ge=1, le=300),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(SecurityEvent)
    if severity and severity != "All":
        q = q.filter(SecurityEvent.severity == severity)
    if event_type and event_type != "All":
        q = q.filter(SecurityEvent.event_type == event_type)
    if department and department != "All":
        q = q.filter(SecurityEvent.department == department)
    rows = q.order_by(SecurityEvent.timestamp.desc()).limit(limit).all()
    users_map = {u.id: u for u in db.query(User).all()}
    return [
        {
            "id": e.id,
            "user_id": e.user_id,
            "employee_name": users_map[e.user_id].full_name if e.user_id in users_map else "Unknown",
            "employee_id": users_map[e.user_id].employee_id if e.user_id in users_map else None,
            "event_type": e.event_type,
            "severity": e.severity,
            "risk_score": e.risk_score,
            "face_similarity": e.face_similarity,
            "typing_anomaly_score": e.typing_anomaly_score,
            "location_anomaly_score": e.location_anomaly_score,
            "ip_address": e.ip_address,
            "location_label": e.location_label,
            "department": e.department,
            "description": e.description,
            "explanation": e.explanation,
            "action_taken": e.action_taken,
            "reviewed": e.reviewed,
            "admin_notes": e.admin_notes,
            "is_demo": e.is_demo,
            "timestamp": e.timestamp.isoformat() if e.timestamp else None,
        }
        for e in rows
    ]


@router.patch("/api/admin/security/events/{event_id}/review")
def review_security_event(
    event_id: str,
    payload: EventReviewRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    ev = db.query(SecurityEvent).filter(SecurityEvent.id == event_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Security event not found.")
    ev.reviewed = True
    ev.reviewed_by = admin.id
    if payload.admin_notes is not None:
        ev.admin_notes = payload.admin_notes
    inc = db.query(IncidentReport).filter(IncidentReport.event_id == event_id).first()
    if inc:
        inc.review_status = payload.review_status
        if payload.admin_notes is not None:
            inc.admin_notes = payload.admin_notes
    db.commit()
    write_audit_log(db, admin, "SECURITY_EVENT_REVIEWED", "security_event", event_id, {"status": payload.review_status})
    return {"ok": True, "event_id": event_id, "reviewed": True}


@router.get("/api/admin/security/reports")
def list_incident_reports(
    severity: Optional[str] = None,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(IncidentReport)
    if severity and severity != "All":
        q = q.filter(IncidentReport.severity == severity)
    rows = q.order_by(IncidentReport.timestamp.desc()).limit(150).all()
    return [
        {
            "id": i.id,
            "incident_code": i.incident_code,
            "employee_id_ref": i.employee_id_ref,
            "employee_name": i.employee_name,
            "session_id": i.session_id,
            "ip_address": i.ip_address,
            "location_label": i.location_label,
            "face_result": i.face_result,
            "typing_anomaly_score": i.typing_anomaly_score,
            "risk_score": i.risk_score,
            "otp_status": i.otp_status,
            "incident_type": i.incident_type,
            "severity": i.severity,
            "action_taken": i.action_taken,
            "review_status": i.review_status,
            "admin_notes": i.admin_notes,
            "is_demo": i.is_demo,
            "timestamp": i.timestamp.isoformat() if i.timestamp else None,
        }
        for i in rows
    ]


@router.get("/api/admin/security/reports/export/csv")
def export_reports_csv(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(IncidentReport).order_by(IncidentReport.timestamp.desc()).all()
    csv_data = export_incidents_csv(rows)
    return PlainTextResponse(
        content=csv_data,
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=security-incidents.csv"},
    )


@router.get("/api/admin/security/reports/export/pdf")
def export_reports_pdf(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    rows = db.query(IncidentReport).order_by(IncidentReport.timestamp.desc()).all()
    pdf_bytes = export_incidents_pdf(rows)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=security-incidents.pdf"},
    )


@router.get("/api/admin/security/reports/{report_id}")
def get_incident_report(report_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    i = db.query(IncidentReport).filter(IncidentReport.id == report_id).first()
    if not i:
        raise HTTPException(status_code=404, detail="Incident report not found.")
    return {
        "id": i.id,
        "incident_code": i.incident_code,
        "event_id": i.event_id,
        "employee_id_ref": i.employee_id_ref,
        "employee_name": i.employee_name,
        "session_id": i.session_id,
        "ip_address": i.ip_address,
        "location_label": i.location_label,
        "face_result": i.face_result,
        "typing_anomaly_score": i.typing_anomaly_score,
        "risk_score": i.risk_score,
        "otp_status": i.otp_status,
        "incident_type": i.incident_type,
        "severity": i.severity,
        "action_taken": i.action_taken,
        "review_status": i.review_status,
        "admin_notes": i.admin_notes,
        "is_demo": i.is_demo,
        "timestamp": i.timestamp.isoformat() if i.timestamp else None,
    }
