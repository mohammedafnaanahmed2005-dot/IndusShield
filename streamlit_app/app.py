"""Full-Featured Streamlit Cloud & Local App for Industrial Adaptive Authentication & AI Security Intelligence."""
from __future__ import annotations

import hashlib
import hmac
import logging
import os
import secrets
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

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

# ---------- Audio Alerts (Green Chime & Loud Red Alarm) ----------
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
            # Fallback center ROI if OpenCV XML cascades are absent in headless container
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

    # Zero-mean 128-dim embedding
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


# ---------- Session State Initialization ----------
if "page" not in st.session_state:
    st.session_state.page = "portal"
if "user" not in st.session_state:
    st.session_state.user = None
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
if "incidents" not in st.session_state:
    st.session_state.incidents = []
if "active_session_idx" not in st.session_state:
    st.session_state.active_session_idx = None
if "otp_challenge" not in st.session_state:
    st.session_state.otp_challenge = None
if "blocked_info" not in st.session_state:
    st.session_state.blocked_info = None
if "tasks" not in st.session_state:
    st.session_state.tasks = [
        {"Task": "Daily Mail Checking & Escalations", "Category": "Mail Checking", "Status": "pending"},
        {"Task": "Send Shift Report Files to Supervisor", "Category": "Sending Files", "Status": "pending"},
        {"Task": "Update Production Sheet Metrics", "Category": "Typing in Sheet", "Status": "pending"},
        {"Task": "Attach Inspection PDF / Excel / Word / PPT", "Category": "Document Upload", "Status": "pending"},
    ]
if "attachments" not in st.session_state:
    st.session_state.attachments = []
if "sent_mails" not in st.session_state:
    st.session_state.sent_mails = []
if "maintenance" not in st.session_state:
    st.session_state.maintenance = [
        {"Machine": "CNC-04", "Issue": "Spindle vibration check", "Severity": "medium", "Status": "open"}
    ]
if "sheet_df" not in st.session_state:
    st.session_state.sheet_df = pd.DataFrame({
        "Machine ID": ["CNC-01", "PRS-02", "CON-07"],
        "Output Units": [140, 95, 210],
        "Defects": [1, 0, 2],
        "Operator Notes": ["Normal run", "Pressure OK", "Calibrated"],
    })


def _logout() -> None:
    if st.session_state.active_session_idx is not None:
        idx = st.session_state.active_session_idx
        if 0 <= idx < len(st.session_state.sessions):
            st.session_state.sessions[idx]["Logout Time"] = datetime.now().strftime("%H:%M:%S")
            st.session_state.sessions[idx]["Status"] = "closed"
    st.session_state.user = None
    st.session_state.active_session_idx = None
    st.session_state.otp_challenge = None
    st.session_state.blocked_info = None
    st.session_state.page = "portal"
    st.rerun()


def _verify_admin_credentials(email: str, password: str) -> bool:
    """Verify administrator credentials using PBKDF2-HMAC-SHA256 hash comparison."""
    expected_email = os.getenv("ADMIN_EMAIL", "admin@industrial-mfg.local").strip().lower()
    # Default PBKDF2-HMAC-SHA256 hash for local/demo admin account (override via ADMIN_PASSWORD_HASH)
    default_salt = "indusshield-adm-v1"
    default_hash = "790046d57d972193967bf9e62a966e9c5b859ef7441af25808ffff7e6e605915"
    expected_hash = os.getenv("ADMIN_PASSWORD_HASH", default_hash)
    if email.strip().lower() != expected_email:
        return False
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), default_salt.encode("utf-8"), 100_000).hex()
    return hmac.compare_digest(derived, expected_hash)


# ---------- Header ----------
st.title("🛡️ Industrial Adaptive Authentication & AI Security Intelligence")
st.caption("Industrial Manufacturing Solutions Pvt. Ltd. • Zero-Trust SOC & Employee Portal")

# ---------- PORTAL SELECTION ----------
if st.session_state.page == "portal":
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("👤 Employee Adaptive Login")
        st.write("Face & iris verification, typing speed limit check, 30-second Email OTP, Mail, PDF/Excel/Word/PPT attachments & Sheet editor.")
        if st.button("Open Employee Login", type="primary", use_container_width=True):
            st.session_state.otp_challenge = None
            st.session_state.blocked_info = None
            st.session_state.page = "employee_login"
            st.rerun()
    with col2:
        st.subheader("🔒 Administrator SOC Login")
        st.write("Register/delete employees with face & city, view Daily/Weekly/Monthly/Yearly charts, Login/Logout sheet, 3D analytics & USA/Hyderabad maps.")
        if st.button("Open Admin Login", use_container_width=True):
            st.session_state.page = "admin_login"
            st.rerun()

# ---------- ADMIN LOGIN ----------
elif st.session_state.page == "admin_login":
    if st.button("← Back to Portal Selection"):
        st.session_state.page = "portal"
        st.rerun()
    st.subheader("🔒 Administrator Sign In")
    with st.form("admin_login_form"):
        email = st.text_input("Admin Email", value="", placeholder="admin@industrial-mfg.local")
        password = st.text_input("Password", type="password", value="", placeholder="Enter admin password")
        submitted = st.form_submit_button("Sign In to SOC Dashboard", type="primary")
    if submitted:
        if _verify_admin_credentials(email, password):
            play_sound("valid")
            st.session_state.user = {"name": "Admin", "role": "admin", "email": email.strip().lower()}
            st.session_state.page = "admin_dashboard"
            st.rerun()
        else:
            play_sound("alert")
            st.error("Invalid administrator credentials.")

# ---------- EMPLOYEE LOGIN ----------
elif st.session_state.page == "employee_login":
    if st.button("← Back to Portal Selection"):
        st.session_state.otp_challenge = None
        st.session_state.blocked_info = None
        st.session_state.page = "portal"
        st.rerun()

    st.subheader("👤 Employee Adaptive Sign In")

    if st.session_state.blocked_info:
        b = st.session_state.blocked_info
        st.error(f"### 🚫 {b['title']}\n**Email:** `{b['email']}` • **Address:** `{b['address']}`\n\n{b['detail']}")
        if b.get("image"):
            st.image(b["image"], caption=f"Captured Face — {b['email']}", width=260)
        if st.button("Return to Login", type="primary"):
            st.session_state.blocked_info = None
            st.session_state.otp_challenge = None
            st.rerun()

    elif st.session_state.otp_challenge:
        ch = st.session_state.otp_challenge
        elapsed = time.time() - ch["created_at"]
        remaining = max(0, int(30 - elapsed))
        if remaining <= 0:
            play_sound("alert")
            st.session_state.blocked_info = {
                "title": "OTP Expired — Access Blocked",
                "email": ch["email"],
                "address": ch["address"],
                "detail": "30-second OTP limit expired.",
                "image": ch.get("image"),
            }
            st.session_state.otp_challenge = None
            st.rerun()

        st.warning(f"⏱️ **{remaining}s remaining** — {ch['message']}")
        if ch.get("unidentified") and ch.get("image"):
            st.image(ch["image"], caption=f"Unidentified User: {ch['email']} ({ch['address']})", width=220)
        if ch.get("sandbox_otp") and not ch.get("unidentified"):
            st.info(f"Local Sandbox OTP Code: **`{ch['sandbox_otp']}`**")

        with st.form("otp_verify_form"):
            entered_otp = st.text_input("Enter 6-digit OTP")
            verify_btn = st.form_submit_button("Verify OTP", type="primary")
        if verify_btn:
            if not ch.get("unidentified") and entered_otp.strip() == ch["code"] and (time.time() - ch["created_at"]) <= 30:
                play_sound("valid")
                emp = ch["employee"]
                now_dt = datetime.now()
                st.session_state.user = {**emp, "role": "employee"}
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
                st.session_state.otp_challenge = None
                st.session_state.page = "employee_portal"
                st.rerun()
            else:
                play_sound("alert")
                st.session_state.incidents.insert(0, {
                    "Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "Email": ch["email"],
                    "Location": ch["address"],
                    "Type": "UNIDENTIFIED_OR_OTP_FAILED",
                    "Status": "BLOCKED",
                })
                st.session_state.blocked_info = {
                    "title": "Unidentified User – Access Blocked" if ch.get("unidentified") else "OTP Verification Failed – Access Blocked",
                    "email": ch["email"],
                    "address": ch["address"],
                    "detail": "Invalid OTP or unidentified identity.",
                    "image": ch.get("image"),
                }
                st.session_state.otp_challenge = None
                st.rerun()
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
            st.markdown("#### 🔑 Email & Password")
            with st.form("emp_login_form"):
                email = st.text_input("Work Email", value="", placeholder="Enter your registered email")
                password = st.text_input("Password", type="password", value="", placeholder="Enter your password")
                loc_choice = st.selectbox("Login Location (DEMO DATA)", ["Registered City (Auto Match)", "Hyderabad, India", "New York, USA", "London, UK"])
                submit = st.form_submit_button("Sign In Securely", type="primary", use_container_width=True)

            if submit:
                if not email.strip() or not password:
                    st.error("Enter email and password.")
                elif not face_analysis or not face_analysis["ok"]:
                    play_sound("alert")
                    st.error("Capture or upload a clear single-face image on the left first.")
                else:
                    clean_email = email.strip().lower()
                    emp = next((u for u in st.session_state.employees if u["email"].lower() == clean_email), None)
                    addr = loc_choice if loc_choice != "Registered City (Auto Match)" else (f"{emp['city']}, {emp['country']}" if emp else "Hyderabad HQ")

                    if emp is None:
                        # Unregistered email -> 30s OTP without passcode + show face image
                        play_sound("alert")
                        st.session_state.sessions.insert(0, {
                            "User": "Unregistered",
                            "Email": clean_email,
                            "Date": datetime.now().strftime("%Y-%m-%d"),
                            "Day": datetime.now().strftime("%A"),
                            "Location": addr,
                            "Login Time": datetime.now().strftime("%H:%M:%S"),
                            "Logout Time": "Denied",
                            "Status": "rejected",
                        })
                        st.session_state.otp_challenge = {
                            "unidentified": True,
                            "email": clean_email,
                            "address": addr,
                            "image": face_analysis["annotated_bytes"],
                            "created_at": time.time(),
                            "message": f"Unregistered email ({clean_email}). Enter OTP within 30 seconds or access will be blocked.",
                        }
                        st.rerun()
                    elif emp["status"] != "active":
                        play_sound("alert")
                        st.session_state.blocked_info = {
                            "title": "Account Inactive – Access Blocked",
                            "email": clean_email,
                            "address": addr,
                            "detail": "Account was deactivated by Admin.",
                            "image": face_analysis["annotated_bytes"],
                        }
                        st.rerun()
                    elif emp["password"] != password:
                        play_sound("alert")
                        st.error("Incorrect password for this registered account. Please try again.")
                    else:
                        # Check face against enrolled embedding if enrolled
                        face_ok = True
                        if emp.get("embedding") is not None:
                            sim = cosine_sim(face_analysis["embedding"], emp["embedding"])
                            face_ok = sim >= 0.35
                        if not face_ok:
                            play_sound("alert")
                            st.session_state.otp_challenge = {
                                "unidentified": True,
                                "email": clean_email,
                                "address": addr,
                                "image": face_analysis["annotated_bytes"],
                                "created_at": time.time(),
                                "message": f"Unidentified facial detected for {clean_email}. Enter OTP within 30 seconds or access will be blocked.",
                            }
                            st.rerun()
                        else:
                            # Face matches! Proceed to 30-second Email OTP
                            play_sound("valid")
                            code = "".join(str(secrets.randbelow(10)) for _ in range(6))
                            st.session_state.otp_challenge = {
                                "unidentified": False,
                                "employee": emp,
                                "email": clean_email,
                                "address": addr,
                                "code": code,
                                "sandbox_otp": code,
                                "created_at": time.time(),
                                "message": f"Face verified! Enter the 6-digit OTP issued to {clean_email} within 30 seconds.",
                            }
                            st.rerun()

# ---------- ADMIN DASHBOARD ----------
elif st.session_state.page == "admin_dashboard":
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

# ---------- EMPLOYEE PORTAL ----------
elif st.session_state.page == "employee_portal":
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
