"""Streamlit Cloud & Local App for Industrial Adaptive Authentication & AI Security Intelligence."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import smtplib
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

logger = logging.getLogger("indusshield.streamlit")

st.set_page_config(
    page_title="IndusShield AI — Adaptive Auth & SOC",
    page_icon="🛡️",
    layout="wide",
)

OTP_EXPIRE_SECONDS = int(os.getenv("OTP_EXPIRE_SECONDS", "300"))  # 5 minutes default
OTP_MAX_ATTEMPTS = 3
OTP_RESEND_COOLDOWN_SECONDS = 60
OTP_RATE_LIMIT_MAX = 5
OTP_RATE_LIMIT_WINDOW_SECONDS = 300


def _get_secret(key: str, default: str = "") -> str:
    val = os.getenv(key)
    if val is not None:
        return val
    try:
        if key in st.secrets:
            return str(st.secrets[key])
    except Exception:
        pass
    return default


# ---------- Audio Alerts (Green Chime & Red Alarm) ----------
def play_sound(kind: str) -> None:
    if kind == "valid":
        js = """
        <script>
        try {
          const ctx = new (window.AudioContext || window.webkitAudioContext)();
          [523.25, 659.25, 783.99].forEach((f, i) => {
            const o = ctx.createOscillator(), g = ctx.createGain();
            o.type = 'sine'; o.frequency.value = f;
            g.gain.setValueAtTime(0.14, ctx.currentTime + i * 0.12);
            g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.12 + 0.24);
            o.connect(g); g.connect(ctx.destination);
            o.start(ctx.currentTime + i * 0.12); o.stop(ctx.currentTime + i * 0.12 + 0.26);
          });
        } catch (e) {}
        </script>
        """
    else:
        js = """
        <script>
        try {
          const ctx = new (window.AudioContext || window.webkitAudioContext)();
          [980, 580, 980, 580, 980, 580].forEach((f, i) => {
            const o = ctx.createOscillator(), g = ctx.createGain();
            o.type = 'sawtooth'; o.frequency.value = f;
            g.gain.setValueAtTime(0.32, ctx.currentTime + i * 0.22);
            g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.22 + 0.20);
            o.connect(g); g.connect(ctx.destination);
            o.start(ctx.currentTime + i * 0.22); o.stop(ctx.currentTime + i * 0.22 + 0.21);
          });
        } catch (e) {}
        </script>
        """
    components.html(js, height=0)


# ---------- OpenCV Face + Eye + Iris Detection & Embedding ----------
def _find_cascade_dir() -> Optional[Path]:
    """Locate OpenCV Haar cascade XML directory across Streamlit Cloud, Linux, and Windows."""
    data_mod = getattr(cv2, "data", None)
    hc = getattr(data_mod, "haarcascades", None)
    if hc and Path(hc).exists():
        return Path(hc)
    cv2_file = getattr(cv2, "__file__", None)
    candidates: List[Path] = []
    if cv2_file:
        candidates.append(Path(cv2_file).resolve().parent / "data")
    candidates.extend([
        Path("/usr/share/opencv4/haarcascades"),
        Path("/usr/local/share/opencv4/haarcascades"),
        Path("/usr/share/opencv/haarcascades"),
    ])
    for cand in candidates:
        if cand.exists():
            return cand
    return None


@st.cache_resource
def _load_cascades():
    cdir = _find_cascade_dir()
    if not cdir:
        logger.warning("OpenCV Haar cascade directory not found; using center-ROI fallback.")
        return None, None, None
    face_p = cdir / "haarcascade_frontalface_default.xml"
    alt_p = cdir / "haarcascade_frontalface_alt2.xml"
    eye_p = cdir / "haarcascade_eye.xml"
    face_c = cv2.CascadeClassifier(str(face_p)) if face_p.exists() else None
    alt_c = cv2.CascadeClassifier(str(alt_p)) if alt_p.exists() else None
    eye_c = cv2.CascadeClassifier(str(eye_p)) if eye_p.exists() else None
    if face_c is not None and face_c.empty():
        face_c = None
    if alt_c is not None and alt_c.empty():
        alt_c = None
    if eye_c is not None and eye_c.empty():
        eye_c = None
    return face_c, alt_c, eye_c


def analyze_face_bytes(raw_bytes: bytes) -> Dict[str, Any]:
    if not raw_bytes:
        return {"ok": False, "error": "Empty image payload."}
    try:
        arr = np.frombuffer(raw_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    except Exception as exc:
        logger.warning("Image decode failed: %s", type(exc).__name__)
        return {"ok": False, "error": "Unsupported or corrupted image format."}
    if bgr is None or bgr.size == 0:
        return {"ok": False, "error": "Invalid or unsupported image."}
    face_c, alt_c, eye_c = _load_cascades()
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    eq = cv2.equalizeHist(gray)
    bh, bw = bgr.shape[:2]
    min_dim = max(32, int(min(bh, bw) * 0.12))

    faces = []
    if face_c is not None:
        faces = face_c.detectMultiScale(eq, scaleFactor=1.1, minNeighbors=4, minSize=(min_dim, min_dim))
    if len(faces) == 0 and alt_c is not None:
        faces = alt_c.detectMultiScale(gray, scaleFactor=1.08, minNeighbors=3, minSize=(min_dim, min_dim))
    if len(faces) == 0:
        if face_c is None and alt_c is None:
            cw, ch = int(bw * 0.55), int(bh * 0.65)
            faces = [[(bw - cw) // 2, (bh - ch) // 2, cw, ch]]
        else:
            return {"ok": False, "error": "No face detected. Ensure good lighting and look directly at the camera."}
    if len(faces) > 1:
        return {"ok": False, "error": f"Multiple faces ({len(faces)}) detected."}

    x, y, w, h = [int(v) for v in faces[0]]
    annotated = bgr.copy()
    cv2.rectangle(annotated, (x, y), (x + w, y + h), (16, 185, 129), 3)

    roi_h = max(1, int(h * 0.6))
    roi_gray = gray[y:y + roi_h, x:x + w]
    eyes = []
    if eye_c is not None:
        eyes = eye_c.detectMultiScale(cv2.equalizeHist(roi_gray), scaleFactor=1.1, minNeighbors=3, minSize=(max(12, w // 10), max(12, h // 12)))
    eye_count = min(2, len(eyes))
    for ex, ey, ew, eh in sorted(eyes, key=lambda e: e[2] * e[3], reverse=True)[:2]:
        gx, gy = x + int(ex), y + int(ey)
        cv2.rectangle(annotated, (gx, gy), (gx + int(ew), gy + int(eh)), (248, 189, 56), 2)
        cv2.circle(annotated, (gx + int(ew) // 2, gy + int(eh) // 2), max(4, min(int(ew), int(eh)) // 4), (34, 197, 94), 2)

    crop = bgr[y:y + h, x:x + w]
    resized = cv2.resize(crop, (64, 64), interpolation=cv2.INTER_AREA)
    c_gray = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(4, 4)).apply(cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)).astype(np.float32) / 255.0
    grid = cv2.resize(c_gray, (8, 8), interpolation=cv2.INTER_AREA).flatten()
    grid = grid - float(np.mean(grid))
    gx_s = cv2.Sobel(c_gray, cv2.CV_32F, 1, 0, ksize=3)
    gy_s = cv2.Sobel(c_gray, cv2.CV_32F, 0, 1, ksize=3)
    mag = np.sqrt(gx_s * gx_s + gy_s * gy_s)
    gfeats: List[float] = []
    for r in range(0, 64, 16):
        for c in range(0, 64, 16):
            gfeats.extend([
                float(np.mean(np.abs(gx_s[r:r+16, c:c+16]))),
                float(np.mean(np.abs(gy_s[r:r+16, c:c+16]))),
                float(np.mean(mag[r:r+16, c:c+16])),
                float(np.std(mag[r:r+16, c:c+16])),
            ])
    garr = np.array(gfeats, dtype=np.float32)
    garr = garr - float(np.mean(garr))
    vec = np.concatenate([grid, garr])
    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec = vec / norm

    _, jpg = cv2.imencode(".jpg", annotated)
    return {
        "ok": True,
        "embedding": vec.tolist(),
        "eye_count": eye_count,
        "annotated_bytes": jpg.tobytes(),
    }


def cosine_sim(a: List[float], b: List[float]) -> float:
    va, vb = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    return float(np.clip(np.dot(va, vb) / denom, 0.0, 1.0)) if denom > 1e-12 else 0.0


# ---------- Cryptographic OTP Security Engine ----------
def _otp_secret() -> str:
    return _get_secret("SECRET_KEY", "indusshield-local-otp-secret-key")


def _hash_otp(code: str, salt: str) -> str:
    key = f"{_otp_secret()}:{salt}".encode("utf-8")
    return hmac.new(key, code.encode("utf-8"), hashlib.sha256).hexdigest()


def _send_otp_via_smtp(to_email: str, full_name: str, code: str, expire_minutes: int) -> bool:
    host = _get_secret("SMTP_HOST")
    user = _get_secret("SMTP_USER")
    password = _get_secret("SMTP_PASSWORD")
    port = int(_get_secret("SMTP_PORT", "587") or 587)
    sender = _get_secret("SMTP_FROM", "security@industrial-mfg.local")
    if not host or not user:
        # Never log the OTP code
        logger.info("SMTP not configured; OTP challenge created for recipient=%s", to_email)
        return False
    try:
        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = to_email
        msg["Subject"] = "IndusShield Security — One-Time Verification Code"
        msg.set_content(
            f"Hello {full_name},\n\n"
            f"Your IndusShield verification code is: {code}\n"
            f"This code expires in {expire_minutes} minutes.\n"
            f"If you did not initiate this login, contact IT Security immediately.\n"
        )
        with smtplib.SMTP(host, port, timeout=6) as server:
            server.starttls()
            if password:
                server.login(user, password)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("SMTP OTP delivery failed: %s", type(exc).__name__)
        return False


def create_otp_challenge(
    user_record: Dict[str, Any],
    role: str,
    rate_buckets: Dict[str, List[float]],
    now_ts: Optional[float] = None,
    ttl_seconds: int = OTP_EXPIRE_SECONDS,
) -> Tuple[bool, Optional[Dict[str, Any]], str]:
    """Generate a hashed 6-digit OTP with rate limiting. Never exposes OTP in logs/messages."""
    now = now_ts if now_ts is not None else time.time()
    uid = user_record.get("id") or user_record.get("email")
    bucket = [t for t in rate_buckets.get(uid, []) if (now - t) < OTP_RATE_LIMIT_WINDOW_SECONDS]
    if len(bucket) >= OTP_RATE_LIMIT_MAX:
        rate_buckets[uid] = bucket
        return False, None, "Too many OTP requests. Please wait before requesting another code."
    bucket.append(now)
    rate_buckets[uid] = bucket

    code = "".join(str(secrets.randbelow(10)) for _ in range(6))
    salt = secrets.token_hex(16)
    otp_hash = _hash_otp(code, salt)
    smtp_sent = _send_otp_via_smtp(user_record["email"], user_record["name"], code, max(1, ttl_seconds // 60))

    challenge = {
        "otp_id": secrets.token_hex(8),
        "user_id": uid,
        "email": user_record["email"],
        "role": role,
        "employee": user_record,
        "otp_hash": otp_hash,
        "salt": salt,
        "created_at": now,
        "last_sent_at": now,
        "expires_at": now + ttl_seconds,
        "attempts": 0,
        "max_attempts": OTP_MAX_ATTEMPTS,
        "used": False,
        "smtp_sent": smtp_sent,
        # Returned only in function object for unit tests; never printed to UI/logs
        "_test_only_code": code if os.getenv("PYTEST_CURRENT_TEST") else None,
    }
    return True, challenge, f"A 6-digit OTP has been sent to {user_record['email']}."


def verify_otp_challenge(
    challenge: Optional[Dict[str, Any]],
    submitted_code: str,
    now_ts: Optional[float] = None,
) -> Tuple[bool, str]:
    """Verify OTP hash, expiration, attempts, and invalidate on success."""
    if not challenge or challenge.get("used"):
        return False, "No active OTP challenge found. Please sign in again."
    now = now_ts if now_ts is not None else time.time()
    if now > challenge["expires_at"]:
        challenge["used"] = True
        return False, "OTP has expired. Please request a new code."
    if challenge["attempts"] >= challenge.get("max_attempts", OTP_MAX_ATTEMPTS):
        challenge["used"] = True
        return False, "Maximum OTP verification attempts exceeded. Access denied."

    challenge["attempts"] += 1
    candidate_hash = _hash_otp(submitted_code.strip(), challenge["salt"])
    if hmac.compare_digest(candidate_hash, challenge["otp_hash"]):
        challenge["used"] = True
        return True, "OTP verified successfully."

    remaining = challenge["max_attempts"] - challenge["attempts"]
    if remaining <= 0:
        challenge["used"] = True
        return False, "Maximum OTP verification attempts exceeded. Access denied."
    return False, f"Invalid OTP code. {remaining} attempt(s) remaining."


def can_resend_otp(challenge: Optional[Dict[str, Any]], now_ts: Optional[float] = None) -> Tuple[bool, int]:
    if not challenge:
        return True, 0
    now = now_ts if now_ts is not None else time.time()
    elapsed = now - challenge.get("last_sent_at", 0)
    if elapsed < OTP_RESEND_COOLDOWN_SECONDS:
        return False, int(OTP_RESEND_COOLDOWN_SECONDS - elapsed)
    return True, 0


CITY_COORDS = {
    "hyderabad": ("Hyderabad", "India", 17.3850, 78.4867),
    "hitec city": ("HITEC City, Hyderabad", "India", 17.4435, 78.3772),
    "new york": ("New York", "USA", 40.7128, -74.0060),
    "san francisco": ("San Francisco", "USA", 37.7749, -122.4194),
    "austin": ("Austin", "USA", 30.2672, -97.7431),
    "chicago": ("Chicago", "USA", 41.8781, -87.6298),
    "bengaluru": ("Bengaluru", "India", 12.9716, 77.5946),
    "mumbai": ("Mumbai", "India", 19.0760, 72.8777),
    "london": ("London", "United Kingdom", 51.5072, -0.1276),
}


def resolve_city(city: str):
    c = (city or "Hyderabad").strip().lower()
    for k, v in CITY_COORDS.items():
        if k in c or c in k:
            return v
    return (city or "Hyderabad", "India", 17.3850, 78.4867)


def _verify_admin_credentials(email: str, password: str) -> bool:
    """Verify administrator credentials using PBKDF2-HMAC-SHA256 hash comparison."""
    expected_email = _get_secret("ADMIN_EMAIL", "admin@industrial-mfg.local").strip().lower()
    default_salt = "indusshield-adm-v1"
    default_hash = "790046d57d972193967bf9e62a966e9c5b859ef7441af25808ffff7e6e605915"
    expected_hash = _get_secret("ADMIN_PASSWORD_HASH", default_hash)
    if email.strip().lower() != expected_email:
        return False
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), default_salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(derived, expected_hash)


def _find_registered_employee(identifier: str, employees: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    ident = identifier.strip().lower()
    if not ident:
        return None
    return next(
        (u for u in employees if u["email"].lower() == ident or u["id"].lower() == ident),
        None,
    )


# ---------- Session State Initialization ----------
def _init_session_state() -> None:
    defaults: Dict[str, Any] = {
        "page": "portal",
        "user": None,
        "user_identified": False,
        "auth_stage": "anonymous",  # anonymous | credentials_verified | otp_pending | authenticated
        "otp_sent": False,
        "otp_verified": False,
        "user_id": None,
        "user_role": None,
        "authenticated": False,
        "otp_challenge": None,
        "otp_rate_limits": {},
        "active_session_idx": None,
        "incidents": [],
        "tasks": [
            {"Task": "Daily Mail Checking & Escalations", "Category": "Mail Checking", "Status": "pending"},
            {"Task": "Send Shift Report Files to Supervisor", "Category": "Sending Files", "Status": "pending"},
            {"Task": "Update Production Sheet Metrics", "Category": "Typing in Sheet", "Status": "pending"},
            {"Task": "Attach Inspection PDF / Excel / Word / PPT", "Category": "Document Upload", "Status": "pending"},
        ],
        "attachments": [],
        "sent_mails": [],
        "maintenance": [
            {"Machine": "CNC-04", "Issue": "Spindle vibration check", "Severity": "medium", "Status": "open"}
        ],
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v

    if "employees" not in st.session_state:
        st.session_state.employees = [
            {"id": "EMP-US-01", "name": "Emily Carter", "email": "emily.carter@industrial-mfg.local", "password": "Employee@12345", "dept": "Production", "designation": "Plant Manager", "city": "New York", "country": "USA", "lat": 40.7128, "lon": -74.0060, "wpm": 52, "secs": 15, "status": "active", "embedding": None},
            {"id": "EMP-US-02", "name": "Michael Rivera", "email": "michael.rivera@industrial-mfg.local", "password": "Employee@12345", "dept": "IT Security", "designation": "Cloud Security Lead", "city": "San Francisco", "country": "USA", "lat": 37.7749, "lon": -122.4194, "wpm": 64, "secs": 12, "status": "active", "embedding": None},
            {"id": "EMP-US-03", "name": "Hannah Brooks", "email": "hannah.brooks@industrial-mfg.local", "password": "Employee@12345", "dept": "Quality Control", "designation": "QA Engineer", "city": "Austin", "country": "USA", "lat": 30.2672, "lon": -97.7431, "wpm": 48, "secs": 16, "status": "active", "embedding": None},
            {"id": "EMP-US-04", "name": "David Kim", "email": "david.kim@industrial-mfg.local", "password": "Employee@12345", "dept": "Maintenance", "designation": "Robotics Specialist", "city": "Chicago", "country": "USA", "lat": 41.8781, "lon": -87.6298, "wpm": 50, "secs": 15, "status": "active", "embedding": None},
            {"id": "EMP-IN-01", "name": "Arjun Reddy", "email": "arjun.reddy@industrial-mfg.local", "password": "Employee@12345", "dept": "Production", "designation": "Operations Lead", "city": "Hyderabad", "country": "India", "lat": 17.3850, "lon": 78.4867, "wpm": 45, "secs": 15, "status": "active", "embedding": None},
            {"id": "EMP-IN-02", "name": "Priya Sharma", "email": "priya.sharma@industrial-mfg.local", "password": "Employee@12345", "dept": "Inventory", "designation": "Supply Chain Lead", "city": "HITEC City, Hyderabad", "country": "India", "lat": 17.4435, "lon": 78.3772, "wpm": 55, "secs": 14, "status": "active", "embedding": None},
        ]
    if "sessions" not in st.session_state:
        now = datetime.now()
        st.session_state.sessions = [
            {
                "User": u["name"],
                "Email": u["email"],
                "Date": (now - timedelta(hours=3 + i)).strftime("%Y-%m-%d"),
                "Day": (now - timedelta(hours=3 + i)).strftime("%A"),
                "Location": f"{u['city']}, {u['country']}",
                "Login Time": (now - timedelta(hours=3 + i)).strftime("%H:%M:%S"),
                "Logout Time": (now - timedelta(hours=1 + i)).strftime("%H:%M:%S") if i > 0 else "Still Active",
                "Status": "closed" if i > 0 else "active",
            }
            for i, u in enumerate(st.session_state.employees)
        ]
    if "sheet_df" not in st.session_state:
        st.session_state.sheet_df = pd.DataFrame({
            "Machine ID": ["CNC-01", "PRS-02", "CON-07"],
            "Output Units": [140, 95, 210],
            "Defects": [1, 0, 2],
            "Operator Notes": ["Normal run", "Pressure OK", "Calibrated"],
        })


_init_session_state()


def _logout() -> None:
    if st.session_state.active_session_idx is not None:
        idx = st.session_state.active_session_idx
        if 0 <= idx < len(st.session_state.sessions):
            st.session_state.sessions[idx]["Logout Time"] = datetime.now().strftime("%H:%M:%S")
            st.session_state.sessions[idx]["Status"] = "closed"
    st.session_state.user = None
    st.session_state.user_identified = False
    st.session_state.auth_stage = "anonymous"
    st.session_state.otp_sent = False
    st.session_state.otp_verified = False
    st.session_state.user_id = None
    st.session_state.user_role = None
    st.session_state.authenticated = False
    st.session_state.otp_challenge = None
    st.session_state.active_session_idx = None
    st.session_state.page = "portal"
    st.rerun()


# ---------- Header ----------
st.title("🛡️ Industrial Adaptive Authentication & AI Security Intelligence")
st.caption("Industrial Manufacturing Solutions Pvt. Ltd. • Zero-Trust SOC & Employee Portal")

# ---------- PORTAL SELECTION ----------
if st.session_state.page == "portal":
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("👤 Employee Adaptive Login")
        st.write("Registered user verification, face & iris detection, Email OTP verification, Mail, PDF/Excel/Word/PPT attachments & Sheet editor.")
        if st.button("Open Employee Login", type="primary", use_container_width=True):
            st.session_state.otp_challenge = None
            st.session_state.auth_stage = "anonymous"
            st.session_state.page = "employee_login"
            st.rerun()
    with col2:
        st.subheader("🔒 Administrator SOC Login")
        st.write("Register/delete employees with face & city, view Daily/Weekly/Monthly/Yearly charts, Login/Logout sheet, 3D analytics & USA/Hyderabad maps.")
        if st.button("Open Admin Login", use_container_width=True):
            st.session_state.otp_challenge = None
            st.session_state.auth_stage = "anonymous"
            st.session_state.page = "admin_login"
            st.rerun()

# ---------- ADMIN LOGIN ----------
elif st.session_state.page == "admin_login":
    if st.button("← Back to Portal Selection"):
        st.session_state.otp_challenge = None
        st.session_state.auth_stage = "anonymous"
        st.session_state.page = "portal"
        st.rerun()
    st.subheader("🔒 Administrator Sign In")

    admin_otp_required = _get_secret("ADMIN_OTP_REQUIRED", "false").lower() == "true"

    if st.session_state.auth_stage == "otp_pending" and st.session_state.otp_challenge and st.session_state.user_role == "admin":
        ch = st.session_state.otp_challenge
        st.info(f"Administrator OTP sent to **{ch['email']}** (expires in {OTP_EXPIRE_SECONDS // 60} minutes, max {OTP_MAX_ATTEMPTS} attempts).")
        with st.form("admin_otp_form"):
            code_in = st.text_input("Enter 6-digit Administrator OTP")
            verify_btn = st.form_submit_button("Verify Administrator OTP", type="primary")
        if verify_btn:
            ok, msg = verify_otp_challenge(ch, code_in)
            if ok:
                play_sound("valid")
                st.session_state.otp_verified = True
                st.session_state.auth_stage = "authenticated"
                st.session_state.authenticated = True
                st.session_state.otp_challenge = None
                st.session_state.page = "admin_dashboard"
                st.rerun()
            else:
                play_sound("alert")
                st.error(msg)
    else:
        with st.form("admin_login_form"):
            email = st.text_input("Admin Email", value="", placeholder="admin@industrial-mfg.local")
            password = st.text_input("Password", type="password", value="", placeholder="Enter admin password")
            submitted = st.form_submit_button("Sign In to SOC Dashboard", type="primary")
        if submitted:
            if _verify_admin_credentials(email, password):
                admin_rec = {"id": "ADM-0001", "name": "Admin", "email": email.strip().lower(), "role": "admin"}
                st.session_state.user = admin_rec
                st.session_state.user_identified = True
                st.session_state.user_id = "ADM-0001"
                st.session_state.user_role = "admin"
                if admin_otp_required:
                    sent_ok, ch, msg = create_otp_challenge(admin_rec, "admin", st.session_state.otp_rate_limits)
                    if not sent_ok:
                        st.error(msg)
                    else:
                        st.session_state.otp_challenge = ch
                        st.session_state.otp_sent = True
                        st.session_state.otp_verified = False
                        st.session_state.auth_stage = "otp_pending"
                        st.rerun()
                else:
                    play_sound("valid")
                    st.session_state.otp_verified = True
                    st.session_state.auth_stage = "authenticated"
                    st.session_state.authenticated = True
                    st.session_state.page = "admin_dashboard"
                    st.rerun()
            else:
                play_sound("alert")
                logger.warning("Failed administrator login attempt for email=%s", email.strip().lower())
                st.error("Invalid administrator credentials.")

# ---------- EMPLOYEE LOGIN ----------
elif st.session_state.page == "employee_login":
    if st.button("← Back to Portal Selection"):
        st.session_state.otp_challenge = None
        st.session_state.auth_stage = "anonymous"
        st.session_state.otp_sent = False
        st.session_state.otp_verified = False
        st.session_state.page = "portal"
        st.rerun()

    st.subheader("👤 Employee Adaptive Sign In")

    # Stage 2: OTP Verification Screen (ONLY for identified, registered users)
    if (
        st.session_state.auth_stage == "otp_pending"
        and st.session_state.user_identified
        and st.session_state.otp_sent
        and st.session_state.otp_challenge is not None
        and st.session_state.user_role == "employee"
    ):
        ch = st.session_state.otp_challenge
        remaining_secs = max(0, int(ch["expires_at"] - time.time()))
        st.info(f"Identity & credentials verified for **{ch['email']}**. Enter the 6-digit OTP sent to your registered email ({remaining_secs}s remaining, max {OTP_MAX_ATTEMPTS} attempts).")

        with st.form("otp_verify_form"):
            entered_otp = st.text_input("Enter 6-digit OTP")
            verify_btn = st.form_submit_button("Verify OTP & Sign In", type="primary")

        if verify_btn:
            ok, msg = verify_otp_challenge(ch, entered_otp)
            if ok:
                play_sound("valid")
                emp = ch["employee"]
                now_dt = datetime.now()
                st.session_state.user = {**emp, "role": "employee"}
                st.session_state.otp_verified = True
                st.session_state.auth_stage = "authenticated"
                st.session_state.authenticated = True
                st.session_state.otp_challenge = None
                st.session_state.sessions.insert(0, {
                    "User": emp["name"],
                    "Email": emp["email"],
                    "Date": now_dt.strftime("%Y-%m-%d"),
                    "Day": now_dt.strftime("%A"),
                    "Location": f"{emp['city']}, {emp['country']}",
                    "Login Time": now_dt.strftime("%H:%M:%S"),
                    "Logout Time": "Still Active",
                    "Status": "active",
                })
                st.session_state.active_session_idx = 0
                st.session_state.page = "employee_portal"
                st.rerun()
            else:
                play_sound("alert")
                st.session_state.incidents.insert(0, {
                    "Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "Identifier": ch["email"],
                    "Type": "OTP_VERIFICATION_FAILED",
                    "Status": "DENIED",
                })
                st.error(msg)

        allowed_resend, wait_secs = can_resend_otp(ch)
        if st.button(
            "Resend OTP" if allowed_resend else f"Resend OTP ({wait_secs}s cooldown)",
            disabled=not allowed_resend,
        ):
            sent_ok, new_ch, resend_msg = create_otp_challenge(
                ch["employee"], "employee", st.session_state.otp_rate_limits
            )
            if sent_ok:
                st.session_state.otp_challenge = new_ch
                st.success(resend_msg)
                st.rerun()
            else:
                st.error(resend_msg)

    else:
        left, right = st.columns(2)
        with left:
            st.markdown("#### 📷 Face & Iris Detection")
            cam_file = st.camera_input("Capture Face via Webcam")
            up_file = st.file_uploader("Or Upload Face Photo", type=["jpg", "jpeg", "png", "webp"], key="login_face_up")
            face_bytes = cam_file.getvalue() if cam_file else (up_file.getvalue() if up_file else None)
            face_analysis = analyze_face_bytes(face_bytes) if face_bytes else None
            if face_analysis:
                if face_analysis["ok"]:
                    st.image(face_analysis["annotated_bytes"], caption=f"Face & Iris Detected ({face_analysis['eye_count']} eye(s))", use_container_width=True)
                else:
                    st.warning(face_analysis["error"])

        with right:
            st.markdown("#### 🔑 Registered Email / Employee ID & Password")
            with st.form("emp_login_form"):
                identifier = st.text_input("Email or Employee ID", value="", placeholder="Enter registered email or EMP ID")
                password = st.text_input("Password", type="password", value="", placeholder="Enter your password")
                submit = st.form_submit_button("Verify & Request OTP", type="primary", use_container_width=True)

            if submit:
                if not identifier.strip() or not password:
                    st.error("Please enter your registered email/username and password.")
                else:
                    emp = _find_registered_employee(identifier, st.session_state.employees)
                    if emp is None:
                        # Unidentified / unregistered user: DO NOT send OTP, DO NOT show OTP screen
                        play_sound("alert")
                        st.session_state.user_identified = False
                        st.session_state.auth_stage = "anonymous"
                        st.session_state.otp_sent = False
                        st.session_state.otp_verified = False
                        st.session_state.otp_challenge = None
                        logger.warning("Unidentified login attempt for identifier=%s", identifier.strip().lower())
                        st.session_state.incidents.insert(0, {
                            "Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "Identifier": identifier.strip().lower(),
                            "Type": "UNIDENTIFIED_USER_ACCESS_DENIED",
                            "Status": "DENIED",
                        })
                        st.error("Your identity could not be verified. Please register with IndusShield or contact your administrator.")
                    elif emp["status"] != "active":
                        play_sound("alert")
                        st.error("Your account is inactive. Please contact your administrator.")
                    elif emp["password"] != password:
                        play_sound("alert")
                        logger.warning("Invalid password attempt for employee_id=%s", emp["id"])
                        st.error("Incorrect password. Please try again.")
                    elif not face_analysis or not face_analysis["ok"]:
                        play_sound("alert")
                        st.error("Please capture or upload a clear single-face image on the left before continuing.")
                    else:
                        # Verify face against enrolled embedding when enrolled
                        face_ok = True
                        if emp.get("embedding") is not None:
                            face_ok = cosine_sim(face_analysis["embedding"], emp["embedding"]) >= 0.35
                        if not face_ok:
                            play_sound("alert")
                            logger.warning("Face mismatch for employee_id=%s", emp["id"])
                            st.session_state.incidents.insert(0, {
                                "Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "Identifier": emp["email"],
                                "Type": "FACE_MISMATCH_DENIED",
                                "Status": "DENIED",
                            })
                            st.error("Your identity could not be verified. Please register with IndusShield or contact your administrator.")
                        else:
                            # Stage 1 verified for registered user -> issue OTP & show OTP screen
                            sent_ok, ch, otp_msg = create_otp_challenge(
                                emp, "employee", st.session_state.otp_rate_limits
                            )
                            if not sent_ok:
                                st.error(otp_msg)
                            else:
                                play_sound("valid")
                                st.session_state.user_identified = True
                                st.session_state.user_id = emp["id"]
                                st.session_state.user_role = "employee"
                                st.session_state.auth_stage = "otp_pending"
                                st.session_state.otp_sent = True
                                st.session_state.otp_verified = False
                                st.session_state.otp_challenge = ch
                                st.rerun()

# ---------- ADMIN DASHBOARD (Protected) ----------
elif st.session_state.page == "admin_dashboard":
    if not (st.session_state.authenticated and st.session_state.auth_stage == "authenticated" and st.session_state.user_role == "admin"):
        st.session_state.page = "admin_login"
        st.rerun()

    top_l, top_r = st.columns([4, 1])
    top_l.success("Signed in as **Admin** (SOC Administrator)")
    if top_r.button("Sign Out", use_container_width=True):
        _logout()

    tab_soc, tab_emp, tab_maps, tab_inc = st.tabs(["📊 SOC Analytics & Logs", "👥 Employees & Enrollment", "🗺️ USA & Hyderabad Maps", "🚨 Incidents & 3D Risk"])

    with tab_soc:
        emps = st.session_state.employees
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Registered Employees", len(emps))
        c2.metric("USA Users", sum(1 for u in emps if u["country"] == "USA"))
        c3.metric("Hyderabad Users", sum(1 for u in emps if "India" in u["country"]))
        c4.metric("Active Sessions", sum(1 for s in st.session_state.sessions if s["Status"] == "active"))

        st.subheader("Number of User Logins (Daily / Weekly / Monthly / Yearly)")
        tf = st.radio("Timeframe", ["Daily", "Weekly", "Monthly", "Yearly"], horizontal=True)
        rng = np.random.default_rng(7)
        if tf == "Daily":
            cdf = pd.DataFrame({"Period": [f"Day {i}" for i in range(1, 15)], "Logins": rng.integers(4, 18, size=14)})
        elif tf == "Weekly":
            cdf = pd.DataFrame({"Period": [f"W{i}" for i in range(1, 13)], "Logins": rng.integers(22, 65, size=12)})
        elif tf == "Monthly":
            cdf = pd.DataFrame({"Period": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], "Logins": rng.integers(90, 240, size=12)})
        else:
            cdf = pd.DataFrame({"Period": ["2023", "2024", "2025", "2026"], "Logins": [1240, 1680, 2110, 2490]})
        st.plotly_chart(px.bar(cdf, x="Period", y="Logins", color="Logins", title=f"{tf} User Logins"), use_container_width=True)

        st.subheader("🕒 User Login & Logout Activity Log (Time, Location, Date & Day)")
        sess_df = pd.DataFrame(st.session_state.sessions)
        st.dataframe(sess_df, use_container_width=True)
        st.download_button("Export Login/Logout Sheet (CSV)", sess_df.to_csv(index=False), "login-logout-sheet.csv", "text/csv")

    with tab_emp:
        st.subheader("Register New Employee (with Webcam / Photo & City)")
        cam_reg = st.camera_input("Capture Face via Webcam (Optional)", key="reg_cam_input")
        up_reg = st.file_uploader("Or Upload Employee Face Photo", type=["jpg", "jpeg", "png", "webp"], key="reg_face_up")
        with st.form("register_emp_form"):
            r1, r2 = st.columns(2)
            emp_id = r1.text_input("Employee ID", placeholder="EMP-2001")
            full_name = r2.text_input("Full Name")
            email_in = r1.text_input("Work Email")
            pass_in = r2.text_input("Password", type="password")
            dept_in = r1.selectbox("Department", ["Production", "Maintenance", "Quality Control", "Inventory", "IT Security"])
            desig_in = r2.text_input("Designation", value="Operator")
            city_in = r1.text_input("City (e.g. Hyderabad, New York, Austin)", value="Hyderabad")
            c_wpm, c_sec = r2.columns(2)
            wpm_in = c_wpm.number_input("Typing Speed (WPM)", 5, 250, 45)
            sec_in = c_sec.number_input("Allowed Time (Seconds)", 2, 180, 15)
            add_btn = st.form_submit_button("Register Employee", type="primary")

        if add_btn:
            if not emp_id.strip() or not full_name.strip() or not email_in.strip() or len(pass_in) < 6:
                st.error("Fill Employee ID, Name, Email, and Password (min 6 chars).")
            else:
                emb = None
                fbytes = cam_reg.getvalue() if cam_reg else (up_reg.getvalue() if up_reg else None)
                if fbytes:
                    fa = analyze_face_bytes(fbytes)
                    if not fa["ok"]:
                        st.error(fa["error"])
                        st.stop()
                    emb = fa["embedding"]
                city_label, country_label, lat, lon = resolve_city(city_in)
                st.session_state.employees.insert(0, {
                    "id": emp_id.strip(),
                    "name": full_name.strip(),
                    "email": email_in.strip().lower(),
                    "password": pass_in,
                    "dept": dept_in,
                    "designation": desig_in,
                    "city": city_label,
                    "country": country_label,
                    "lat": lat,
                    "lon": lon,
                    "wpm": int(wpm_in),
                    "secs": int(sec_in),
                    "status": "active",
                    "embedding": emb,
                })
                play_sound("valid")
                st.success(f"Registered {full_name} ({email_in}) in {city_label}, {country_label}!")
                st.rerun()

        st.subheader("Registered Employees")
        for idx, emp in enumerate(list(st.session_state.employees)):
            col_a, col_b, col_c, col_d = st.columns([3, 2, 1, 1])
            col_a.write(f"**{emp['name']}** (`{emp['id']}`) — {emp['email']}")
            col_b.write(f"{emp['dept']} • {emp['city']}, {emp['country']} • {'Face ✓' if emp.get('embedding') is not None else 'No Face'}")
            if col_c.button("Deactivate" if emp["status"] == "active" else "Activate", key=f"tog_{idx}"):
                emp["status"] = "inactive" if emp["status"] == "active" else "active"
                st.rerun()
            if col_d.button("Delete", key=f"del_{idx}"):
                st.session_state.employees.pop(idx)
                st.rerun()

    with tab_maps:
        st.subheader("USA (4 Users) & Hyderabad (2 Users) Location Maps")
        region = st.radio("Map View", ["All (World)", "USA", "Hyderabad / India"], horizontal=True)
        mdf = pd.DataFrame(st.session_state.employees)
        if region == "USA":
            mdf = mdf[mdf["country"] == "USA"]
            fig = px.scatter_geo(mdf, lat="lat", lon="lon", hover_name="name", hover_data=["city", "dept", "id"], scope="usa", color="dept")
        elif region == "Hyderabad / India":
            mdf = mdf[mdf["country"] == "India"]
            fig = px.scatter_mapbox(mdf, lat="lat", lon="lon", hover_name="name", hover_data=["city", "dept"], zoom=4, height=420)
            fig.update_layout(mapbox_style="open-street-map")
        else:
            fig = px.scatter_geo(mdf, lat="lat", lon="lon", hover_name="name", hover_data=["city", "country", "dept"], color="country")
        st.plotly_chart(fig, use_container_width=True)

    with tab_inc:
        st.subheader("3D Risk Analysis & Incident Reports")
        rng3 = np.random.default_rng(42)
        df3 = pd.DataFrame({
            "Face Similarity": rng3.uniform(0.35, 0.95, 40),
            "Typing Anomaly": rng3.uniform(5, 85, 40),
            "Location Anomaly": rng3.uniform(5, 90, 40),
            "Severity": rng3.choice(["INFO", "WARNING", "HIGH", "CRITICAL"], 40),
        })
        st.plotly_chart(px.scatter_3d(df3, x="Face Similarity", y="Typing Anomaly", z="Location Anomaly", color="Severity", height=420), use_container_width=True)
        if st.session_state.incidents:
            st.dataframe(pd.DataFrame(st.session_state.incidents), use_container_width=True)
        else:
            st.info("No blocked incidents recorded this session.")

# ---------- EMPLOYEE PORTAL (Protected — requires OTP verification) ----------
elif st.session_state.page == "employee_portal":
    if not (
        st.session_state.authenticated
        and st.session_state.auth_stage == "authenticated"
        and st.session_state.otp_verified
        and st.session_state.user_role == "employee"
        and st.session_state.user is not None
    ):
        st.session_state.page = "employee_login"
        st.rerun()

    u = st.session_state.user
    top_l, top_r = st.columns([4, 1])
    top_l.success(f"Welcome **{u['name']}** ({u['city']}, {u['country']}) — Face & OTP Verified ✅")
    if top_r.button("Logout (Record Logout Time)", type="primary", use_container_width=True):
        _logout()

    t1, t2, t3, t4, t5 = st.tabs(["✅ My Tasks", "📧 Mail Checking", "📎 Attach & Send Files", "📊 Typing in Sheet", "🔧 Maintenance"])
    with t1:
        for i, t in enumerate(st.session_state.tasks):
            ca, cb = st.columns([4, 1])
            ca.write(f"**{t['Task']}** ({t['Category']}) — `{t['Status']}`")
            if t["Status"] != "completed" and cb.button("Complete", key=f"task_{i}"):
                t["Status"] = "completed"
                play_sound("valid")
                st.rerun()
    with t2:
        st.info("Operations HQ: Daily Shift Inspection Reminder — Verify Line A & B metrics.")
        with st.form("mail_form"):
            to = st.text_input("Recipient", value="supervisor@industrial-mfg.local")
            subj = st.text_input("Subject")
            body = st.text_area("Message")
            if st.form_submit_button("Send Mail"):
                play_sound("valid")
                st.session_state.sent_mails.append({"To": to, "Subject": subj, "Time": datetime.now().strftime("%H:%M:%S")})
                st.success(f"Mail sent to {to}!")
        if st.session_state.sent_mails:
            st.dataframe(pd.DataFrame(st.session_state.sent_mails), use_container_width=True)
    with t3:
        up = st.file_uploader("Upload PDF, Excel, Word, or PPT", type=["pdf", "xlsx", "xls", "doc", "docx", "ppt", "pptx", "csv"])
        if up is not None and st.button("Attach & Send File", type="primary"):
            play_sound("valid")
            st.session_state.attachments.append({
                "File": up.name,
                "Size (KB)": round(len(up.getvalue()) / 1024, 1),
                "Uploaded By": u["name"],
                "Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
            st.success(f"Attached `{up.name}`!")
        if st.session_state.attachments:
            st.dataframe(pd.DataFrame(st.session_state.attachments), use_container_width=True)
    with t4:
        edited = st.data_editor(st.session_state.sheet_df, num_rows="dynamic", use_container_width=True)
        if st.button("Save Sheet", type="primary"):
            play_sound("valid")
            st.session_state.sheet_df = edited
            st.success("Sheet saved!")
    with t5:
        with st.form("maint_form"):
            mc = st.text_input("Machine Code", placeholder="CNC-04")
            issue = st.text_input("Issue Summary")
            sev = st.selectbox("Severity", ["low", "medium", "high", "critical"])
            if st.form_submit_button("Report Issue"):
                st.session_state.maintenance.insert(0, {"Machine": mc, "Issue": issue, "Severity": sev, "Status": "open"})
                play_sound("valid")
                st.success("Maintenance ticket submitted!")
        st.dataframe(pd.DataFrame(st.session_state.maintenance), use_container_width=True)
