"""Authentication endpoints with Argon2id, JWT, refresh-token rotation, and RBAC."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, write_audit_log
from app.core.config import settings
from app.core.rate_limit import rate_limiter
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_csrf_token,
    sha256_hash,
    verify_password,
)
from app.database.seed import seed_database
from app.database.session import Base, engine, get_db
from app.location.provider import location_service
from app.models.models import AuthSession, LoginLocation, SecurityEvent, TrustedDevice, User
from app.schemas.schemas import LoginRequest, RefreshRequest, TokenResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _user_dict(user: User) -> dict:
    active_tp = next((t for t in user.typing_profiles if t.active), None)
    expected_secs = 15.0
    if active_tp and isinstance(active_tp.scaler_params, dict):
        expected_secs = float(active_tp.scaler_params.get("expected_typing_seconds") or 15.0)
    return {
        "id": user.id,
        "employee_id": user.employee_id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "department": user.department,
        "designation": user.designation,
        "status": user.status,
        "biometric_consent": user.biometric_consent,
        "has_face_profile": any(fp.active for fp in user.face_profiles),
        "has_typing_profile": active_tp is not None,
        "baseline_wpm": active_tp.baseline_wpm if active_tp else 45.0,
        "expected_typing_seconds": expected_secs,
        "is_demo": user.is_demo,
    }


@router.get("/registered-employees")
def list_registered_employees(db: Session = Depends(get_db)):
    """Public directory of registered active employees (no secrets) so newly registered users show up on login."""
    users = (
        db.query(User)
        .filter(User.role == "employee", User.status == "active")
        .order_by(User.created_at.desc())
        .limit(100)
        .all()
    )
    return [_user_dict(u) for u in users]


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str, csrf_token: str) -> None:
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.JWT_ACCESS_EXPIRE_MINUTES * 60,
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.JWT_REFRESH_EXPIRE_DAYS * 86400,
    )
    response.set_cookie(
        key="csrf_token",
        value=csrf_token,
        httponly=False,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.JWT_REFRESH_EXPIRE_DAYS * 86400,
    )


def _ensure_db_ready(db: Session) -> None:
    """Guarantee tables & initial seed exist even on fresh serverless cold starts."""
    if db.query(User).count() == 0:
        Base.metadata.create_all(bind=engine)
        seed_database(db)


@router.post("/admin/login", response_model=TokenResponse)
def admin_login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    _ensure_db_ready(db)
    client_ip = request.client.host if request.client else "127.0.0.1"
    rate_limiter.check(f"admin_login:{client_ip}", max_requests=15, window_seconds=60)

    clean_email = payload.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == clean_email, User.role == "admin").first()
    if not user or not verify_password(payload.password, user.password_hash):
        db.add(SecurityEvent(
            event_type="ADMIN_LOGIN_FAILED",
            severity="WARNING",
            risk_score=40.0,
            ip_address=client_ip,
            description=f"Failed admin login attempt for {payload.email}.",
            action_taken="denied",
        ))
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid administrator credentials.")

    if user.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator account is inactive.")

    csrf_token = generate_csrf_token()
    now = datetime.now(timezone.utc)
    sess = AuthSession(
        user_id=user.id,
        csrf_token=csrf_token,
        ip_address=client_ip,
        user_agent=(request.headers.get("user-agent") or "")[:250],
        device_fingerprint=payload.device_fingerprint or sha256_hash(client_ip)[:24],
        location_label="Admin Console",
        status="active",
        risk_score=0.0,
        risk_level="LOW",
        face_verified=False,
        typing_verified=False,
        monitoring_active=False,  # Admin has NO biometric monitoring
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS),
    )
    db.add(sess)
    db.flush()

    access_token = create_access_token(user.id, user.role, session_id=sess.id)
    refresh_token = create_refresh_token(user.id, session_id=sess.id)
    sess.refresh_token_hash = sha256_hash(refresh_token)
    db.commit()

    _set_auth_cookies(response, access_token, refresh_token, csrf_token)
    write_audit_log(db, user, "ADMIN_LOGIN", "session", sess.id, ip_address=client_ip)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        session_id=sess.id,
        user=_user_dict(user),
        requires_biometrics=False,
        risk_score=0.0,
        risk_level="LOW",
        csrf_token=csrf_token,
    )


@router.post("/employee/login", response_model=TokenResponse)
def employee_login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    _ensure_db_ready(db)
    client_ip = request.client.host if request.client else "127.0.0.1"
    rate_limiter.check(f"emp_login:{client_ip}", max_requests=20, window_seconds=60)

    clean_email = payload.email.strip().lower()
    user = db.query(User).filter(func.lower(User.email) == clean_email, User.role == "employee").first()
    if not user:
        db.add(SecurityEvent(
            user_id=None,
            event_type="LOGIN_FAILED",
            severity="HIGH",
            risk_score=82.0,
            ip_address=client_ip,
            location_label=clean_email,
            department="External",
            description=f"Unregistered user login attempt for {clean_email}.",
            action_taken="rejected",
        ))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="UNREGISTERED_USER: This email is not registered.",
        )

    if not verify_password(payload.password, user.password_hash):
        db.add(SecurityEvent(
            user_id=user.id,
            event_type="LOGIN_FAILED",
            severity="WARNING",
            risk_score=55.0,
            ip_address=client_ip,
            location_label=user.email,
            department=user.department,
            description=f"Wrong password attempt for registered user {user.email}.",
            action_taken="rejected",
        ))
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="INVALID_PASSWORD: Incorrect password for this registered account.",
        )

    if user.status != "active":
        db.add(SecurityEvent(
            user_id=user.id,
            event_type="LOGIN_FAILED",
            severity="CRITICAL",
            risk_score=90.0,
            ip_address=client_ip,
            location_label=user.email,
            department=user.department,
            description=f"Blocked login attempt for {user.status} account ({user.email}).",
            action_taken="blocked",
        ))
        db.commit()
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"Account is {user.status}. Access blocked.")

    # Check device fingerprint trust
    fp = payload.device_fingerprint or sha256_hash(request.headers.get("user-agent") or client_ip)[:32]
    known_dev = db.query(TrustedDevice).filter(TrustedDevice.user_id == user.id, TrustedDevice.device_fingerprint == fp).first()
    device_risk = 5.0 if known_dev else 22.0
    if not known_dev:
        db.add(TrustedDevice(
            user_id=user.id,
            device_fingerprint=fp,
            device_name=payload.device_name or "Workstation Browser",
            browser=(request.headers.get("user-agent") or "Browser")[:60],
            is_trusted=True,
        ))

    # Lookup previous location for Haversine & impossible-travel calculation
    prev_loc = (
        db.query(LoginLocation)
        .filter(LoginLocation.user_id == user.id)
        .order_by(LoginLocation.timestamp.desc())
        .first()
    )
    hours_since = None
    if prev_loc and prev_loc.timestamp:
        prev_ts = prev_loc.timestamp
        if prev_ts.tzinfo is None:
            prev_ts = prev_ts.replace(tzinfo=timezone.utc)
        hours_since = max(0.05, (datetime.now(timezone.utc) - prev_ts).total_seconds() / 3600.0)

    active_tp = next((t for t in user.typing_profiles if t.active), None)
    registered_city = ""
    if active_tp and isinstance(active_tp.scaler_params, dict):
        registered_city = (active_tp.scaler_params.get("city") or "").strip().lower()

    hint = (payload.location_hint or "").strip().lower()
    if hint in ("", "auto") and registered_city:
        hint = registered_city

    loc = location_service.lookup(
        ip_address=None if hint else client_ip,
        demo_preset=hint or "hyderabad",
        prev_lat=prev_loc.latitude if prev_loc else None,
        prev_lon=prev_loc.longitude if prev_loc else None,
        hours_since_prev=hours_since,
    )

    # Enforce registered city/address match for registered employees
    attempted_city = (loc.get("city") or "").strip().lower()
    if registered_city and attempted_city:
        same_city = (registered_city in attempted_city) or (attempted_city in registered_city)
        if not same_city:
            db.add(SecurityEvent(
                user_id=user.id,
                event_type="LOCATION_MISMATCH_BLOCKED",
                severity="CRITICAL",
                risk_score=96.0,
                location_anomaly_score=95.0,
                ip_address=loc["ip_address"],
                location_label=user.email,
                department=user.department,
                description=f"Blocked login for {user.email}: registered in {registered_city.title()}, attempted from {loc['city']}.",
                action_taken="blocked",
                is_demo=loc["is_demo"],
            ))
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Location mismatch BLOCKED: {user.email} is registered in {registered_city.title()}, not {loc['city']}.",
            )

    initial_risk = round(min(100.0, device_risk * 0.4 + loc["risk_score"] * 0.6), 1)
    initial_level = "HIGH" if initial_risk >= 71 else ("MEDIUM" if initial_risk >= 31 else "LOW")

    csrf_token = generate_csrf_token()
    now = datetime.now(timezone.utc)
    sess = AuthSession(
        user_id=user.id,
        csrf_token=csrf_token,
        ip_address=loc["ip_address"],
        user_agent=(request.headers.get("user-agent") or "")[:250],
        device_fingerprint=fp,
        location_label=loc["location_label"],
        status="active",
        risk_score=initial_risk,
        risk_level=initial_level,
        face_verified=False,
        typing_verified=False,
        monitoring_active=True,
        created_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS),
    )
    db.add(sess)
    db.flush()

    db.add(LoginLocation(
        user_id=user.id,
        session_id=sess.id,
        ip_address=loc["ip_address"],
        city=loc["city"],
        region=loc["region"],
        country=loc["country"],
        location_label=loc["location_label"],
        latitude=loc["latitude"],
        longitude=loc["longitude"],
        distance_km=loc["distance_km"],
        risk_score=loc["risk_score"],
        status=loc["status"],
        provider=loc["provider"],
        is_impossible_travel=loc["is_impossible_travel"],
        is_demo=loc["is_demo"],
    ))

    db.add(SecurityEvent(
        user_id=user.id,
        session_id=sess.id,
        event_type="LOGIN_SUCCESS" if initial_level == "LOW" else "LOCATION_ANOMALY",
        severity="INFO" if initial_level == "LOW" else ("HIGH" if initial_level == "HIGH" else "WARNING"),
        risk_score=initial_risk,
        location_anomaly_score=loc["risk_score"],
        device_anomaly_score=device_risk,
        ip_address=loc["ip_address"],
        location_label=loc["location_label"],
        department=user.department,
        description=f"Employee credential verification completed from {loc['location_label']}.",
        action_taken="proceed_to_biometric_verification",
        is_demo=loc["is_demo"],
    ))

    access_token = create_access_token(user.id, user.role, session_id=sess.id)
    refresh_token = create_refresh_token(user.id, session_id=sess.id)
    sess.refresh_token_hash = sha256_hash(refresh_token)
    db.commit()

    _set_auth_cookies(response, access_token, refresh_token, csrf_token)
    write_audit_log(db, user, "EMPLOYEE_LOGIN_STAGE1", "session", sess.id, {"location": loc["location_label"]}, client_ip)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        session_id=sess.id,
        user=_user_dict(user),
        requires_biometrics=True,
        risk_score=initial_risk,
        risk_level=initial_level,
        csrf_token=csrf_token,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh_tokens(payload: RefreshRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    raw_refresh = payload.refresh_token or request.cookies.get("refresh_token")
    if not raw_refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token required.")
    decoded = decode_token(raw_refresh)
    if not decoded or decoded.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    sid = decoded.get("sid")
    sess = db.query(AuthSession).filter(AuthSession.id == sid).first()
    if not sess or sess.status in ("revoked", "suspended", "closed"):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session has been revoked.")

    if sess.refresh_token_hash != sha256_hash(raw_refresh):
        # Token reuse detected -> revoke session immediately
        sess.status = "revoked"
        db.commit()
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token reuse detected. Session revoked.")

    user = db.query(User).filter(User.id == sess.user_id).first()
    if not user or user.status != "active":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Account inactive.")

    # Rotate refresh token
    new_access = create_access_token(user.id, user.role, session_id=sess.id)
    new_refresh = create_refresh_token(user.id, session_id=sess.id)
    new_csrf = generate_csrf_token()
    sess.refresh_token_hash = sha256_hash(new_refresh)
    sess.csrf_token = new_csrf
    sess.last_seen_at = datetime.now(timezone.utc)
    db.commit()

    _set_auth_cookies(response, new_access, new_refresh, new_csrf)
    return TokenResponse(
        access_token=new_access,
        refresh_token=new_refresh,
        session_id=sess.id,
        user=_user_dict(user),
        requires_biometrics=(user.role == "employee" and not sess.face_verified),
        risk_score=sess.risk_score,
        risk_level=sess.risk_level,
        csrf_token=new_csrf,
    )


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get("access_token")
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header.split(" ", 1)[1]
    if token:
        decoded = decode_token(token)
        if decoded and decoded.get("sid"):
            sess = db.query(AuthSession).filter(AuthSession.id == decoded["sid"]).first()
            if sess:
                sess.status = "closed"
                sess.monitoring_active = False
                sess.refresh_token_hash = None
                sess.last_seen_at = datetime.now(timezone.utc)
                db.commit()
    response.delete_cookie("access_token")
    response.delete_cookie("refresh_token")
    response.delete_cookie("csrf_token")
    return {"ok": True, "message": "Logged out and session revoked."}


@router.get("/me")
def get_me(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    sid = getattr(request.state, "session_id", None)
    sess = db.query(AuthSession).filter(AuthSession.id == sid).first() if sid else None
    data = _user_dict(user)
    data["session"] = {
        "id": sess.id,
        "status": sess.status,
        "risk_score": sess.risk_score,
        "risk_level": sess.risk_level,
        "face_verified": sess.face_verified,
        "typing_verified": sess.typing_verified,
        "otp_verified": sess.otp_verified,
        "monitoring_active": sess.monitoring_active,
        "location_label": sess.location_label,
    } if sess else None
    return data
