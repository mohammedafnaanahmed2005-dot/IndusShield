"""Streamlit Cloud & Local App for Industrial Adaptive Authentication & AI Security Intelligence.

Includes working Admin Login, Employee Login, Green/Red audio alerts, 4 USA + 2 Hyderabad users,
USA & Hyderabad maps, Daily/Weekly/Monthly/Yearly login charts, Login/Logout times,
and Employee Tasks (Mail Checking, Sending Files, Typing in Sheet, PDF/Excel/Word/PPT upload).
"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(
    page_title="IndusShield AI — Adaptive Auth & SOC",
    page_icon="🛡️",
    layout="wide",
)

# ---------- Sound effects via Web Audio API ----------
def play_sound(kind: str) -> None:
    if kind == "valid":
        js = """
        <script>
        try {
          const ctx = new (window.AudioContext || window.webkitAudioContext)();
          [523.25, 659.25, 783.99].forEach((f, i) => {
            const o = ctx.createOscillator(), g = ctx.createGain();
            o.type = 'sine'; o.frequency.value = f;
            g.gain.setValueAtTime(0.12, ctx.currentTime + i * 0.12);
            g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.12 + 0.22);
            o.connect(g); g.connect(ctx.destination);
            o.start(ctx.currentTime + i * 0.12); o.stop(ctx.currentTime + i * 0.12 + 0.24);
          });
        } catch (e) {}
        </script>
        """
    else:
        js = """
        <script>
        try {
          const ctx = new (window.AudioContext || window.webkitAudioContext)();
          [920, 620, 920, 620].forEach((f, i) => {
            const o = ctx.createOscillator(), g = ctx.createGain();
            o.type = 'sawtooth'; o.frequency.value = f;
            g.gain.setValueAtTime(0.16, ctx.currentTime + i * 0.2);
            g.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + i * 0.2 + 0.18);
            o.connect(g); g.connect(ctx.destination);
            o.start(ctx.currentTime + i * 0.2); o.stop(ctx.currentTime + i * 0.2 + 0.19);
          });
        } catch (e) {}
        </script>
        """
    components.html(js, height=0)


# ---------- 4 USA + 2 Hyderabad users ----------
USERS = [
    {"id": "EMP-US-01", "name": "Emily Carter", "email": "emily.carter@industrial-mfg.local", "dept": "Production", "city": "New York", "country": "USA", "lat": 40.7128, "lon": -74.0060, "wpm": 52, "secs": 15},
    {"id": "EMP-US-02", "name": "Michael Rivera", "email": "michael.rivera@industrial-mfg.local", "dept": "IT Security", "city": "San Francisco", "country": "USA", "lat": 37.7749, "lon": -122.4194, "wpm": 64, "secs": 12},
    {"id": "EMP-US-03", "name": "Hannah Brooks", "email": "hannah.brooks@industrial-mfg.local", "dept": "Quality Control", "city": "Austin", "country": "USA", "lat": 30.2672, "lon": -97.7431, "wpm": 48, "secs": 16},
    {"id": "EMP-US-04", "name": "David Kim", "email": "david.kim@industrial-mfg.local", "dept": "Maintenance", "city": "Chicago", "country": "USA", "lat": 41.8781, "lon": -87.6298, "wpm": 50, "secs": 15},
    {"id": "EMP-IN-01", "name": "Arjun Reddy", "email": "arjun.reddy@industrial-mfg.local", "dept": "Production", "city": "Hyderabad HQ", "country": "India", "lat": 17.3850, "lon": 78.4867, "wpm": 45, "secs": 15},
    {"id": "EMP-IN-02", "name": "Priya Sharma", "email": "priya.sharma@industrial-mfg.local", "dept": "Inventory", "city": "HITEC City, Hyderabad", "country": "India", "lat": 17.4435, "lon": 78.3772, "wpm": 55, "secs": 14},
]

# ---------- Session State Initialization ----------
if "page" not in st.session_state:
    st.session_state.page = "portal"
if "user" not in st.session_state:
    st.session_state.user = None
if "active_session_idx" not in st.session_state:
    st.session_state.active_session_idx = None
if "sessions" not in st.session_state:
    now = datetime.now()
    st.session_state.sessions = [
        {"User": u["name"], "Email": u["email"], "City": f"{u['city']}, {u['country']}", "Date": (now - timedelta(hours=3 + i)).strftime("%Y-%m-%d"), "Day": (now - timedelta(hours=3 + i)).strftime("%A"), "Login Time": (now - timedelta(hours=3 + i)).strftime("%H:%M:%S"), "Logout Time": (now - timedelta(hours=1 + i)).strftime("%H:%M:%S") if i > 0 else "Active", "Status": "closed" if i > 0 else "active"}
        for i, u in enumerate(USERS)
    ]
if "attachments" not in st.session_state:
    st.session_state.attachments = []
if "sent_mails" not in st.session_state:
    st.session_state.sent_mails = []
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
    st.session_state.page = "portal"
    st.rerun()


# ---------- Navigation Header ----------
st.title("🛡️ Industrial Adaptive Authentication & AI Security Intelligence")
st.caption("Industrial Manufacturing Solutions Pvt. Ltd. • USA (4 Users) & Hyderabad (2 Users)")

if st.session_state.page == "portal":
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("👤 Employee Portal Login")
        st.write("Login with registered USA/Hyderabad employee credentials, camera check, green/red alert sound, mail checking, file sending, typing sheet & PDF/Excel/Word/PPT attachments.")
        if st.button("Open Employee Login", type="primary", use_container_width=True):
            st.session_state.page = "employee_login"
            st.rerun()
    with col2:
        st.subheader("🔒 Administrator SOC Login")
        st.write("Access Daily/Weekly/Monthly/Yearly login graphs, User Login & Logout Times, USA & Hyderabad interactive maps, and 3D risk analytics.")
        if st.button("Open Admin Login", use_container_width=True):
            st.session_state.page = "admin_login"
            st.rerun()

    st.divider()
    st.info("**Demo Credentials** — Admin: `admin@industrial-mfg.local` / `Admin@12345`  |  Any Employee: password `Employee@12345`")

elif st.session_state.page == "admin_login":
    if st.button("← Back to Portal Selection"):
        st.session_state.page = "portal"
        st.rerun()
    st.subheader("🔒 Administrator Sign In")
    with st.form("admin_login_form"):
        email = st.text_input("Admin Email", value="admin@industrial-mfg.local")
        password = st.text_input("Password", type="password", value="Admin@12345")
        submitted = st.form_submit_button("Sign In to SOC Dashboard", type="primary")
    if submitted:
        if email.strip().lower() == "admin@industrial-mfg.local" and password == "Admin@12345":
            play_sound("valid")
            st.session_state.user = {"name": "Admin", "role": "admin", "email": email}
            st.session_state.page = "admin_dashboard"
            st.rerun()
        else:
            play_sound("alert")
            st.error("Invalid administrator credentials.")

elif st.session_state.page == "employee_login":
    if st.button("← Back to Portal Selection"):
        st.session_state.page = "portal"
        st.rerun()
    st.subheader("👤 Employee Adaptive Sign In")
    left, right = st.columns(2)
    with left:
        st.markdown("#### 📷 Face & Iris Capture")
        cam_img = st.camera_input("Look into camera for verification")
        if cam_img is not None:
            st.success("Face frame captured — ready for verification.")
    with right:
        st.markdown("#### 🔑 Email & Password")
        email = st.text_input("Email", placeholder="Enter your registered email")
        password = st.text_input("Password", type="password", placeholder="Enter your password")
        if st.button("Sign In Securely", type="primary", use_container_width=True):
            matched = next((u for u in USERS if u["email"].lower() == email.strip().lower()), None)
            if matched and password == "Employee@12345":
                play_sound("valid")
                st.session_state.user = {**matched, "role": "employee"}
                now_dt = datetime.now()
                st.session_state.sessions.insert(0, {
                    "User": matched["name"],
                    "Email": matched["email"],
                    "City": f"{matched['city']}, {matched['country']}",
                    "Date": now_dt.strftime("%Y-%m-%d"),
                    "Day": now_dt.strftime("%A"),
                    "Login Time": now_dt.strftime("%H:%M:%S"),
                    "Logout Time": "Active",
                    "Status": "active",
                })
                st.session_state.active_session_idx = 0
                st.session_state.page = "employee_portal"
                st.rerun()
            else:
                play_sound("alert")
                st.error(f"Unidentified user ({email or 'unknown'})! Loud alarm triggered.")

elif st.session_state.page == "admin_dashboard":
    top_l, top_r = st.columns([4, 1])
    top_l.success(f"Signed in as **{st.session_state.user['name']}** (SOC Admin)")
    if top_r.button("Sign Out", use_container_width=True):
        _logout()

    # KPIs
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Registered Users", len(USERS))
    c2.metric("USA Users", sum(1 for u in USERS if u["country"] == "USA"))
    c3.metric("Hyderabad Users", sum(1 for u in USERS if u["country"] == "India"))
    c4.metric("Active Sessions", sum(1 for s in st.session_state.sessions if s["Status"] == "active"))

    # Daily / Weekly / Monthly / Yearly Login Charts
    st.subheader("📊 Number of User Logins (Daily / Weekly / Monthly / Yearly)")
    tf = st.radio("Timeframe", ["Daily", "Weekly", "Monthly", "Yearly"], horizontal=True)
    rng = np.random.default_rng(7)
    if tf == "Daily":
        chart_df = pd.DataFrame({"Period": [f"Day {i}" for i in range(1, 15)], "Logins": rng.integers(4, 18, size=14)})
    elif tf == "Weekly":
        chart_df = pd.DataFrame({"Period": [f"W{i}" for i in range(1, 13)], "Logins": rng.integers(22, 65, size=12)})
    elif tf == "Monthly":
        chart_df = pd.DataFrame({"Period": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], "Logins": rng.integers(90, 240, size=12)})
    else:
        chart_df = pd.DataFrame({"Period": ["2023", "2024", "2025", "2026"], "Logins": [1240, 1680, 2110, 2490]})
    st.plotly_chart(px.bar(chart_df, x="Period", y="Logins", color="Logins", title=f"{tf} User Logins"), use_container_width=True)

    # USA + Hyderabad Maps
    st.subheader("🗺️ USA & Hyderabad User Location Maps")
    region = st.radio("Map View", ["All (World)", "USA (4 Users)", "Hyderabad (2 Users)"], horizontal=True)
    mdf = pd.DataFrame(USERS)
    if region == "USA (4 Users)":
        mdf = mdf[mdf["country"] == "USA"]
        scope = "usa"
        fig_map = px.scatter_geo(mdf, lat="lat", lon="lon", hover_name="name", hover_data=["city", "dept", "id"], scope=scope, color="dept")
    elif region == "Hyderabad (2 Users)":
        mdf = mdf[mdf["country"] == "India"]
        fig_map = px.scatter_mapbox(mdf, lat="lat", lon="lon", hover_name="name", hover_data=["city", "dept"], zoom=10, height=400)
        fig_map.update_layout(mapbox_style="open-street-map")
    else:
        fig_map = px.scatter_geo(mdf, lat="lat", lon="lon", hover_name="name", hover_data=["city", "country", "dept"], color="country")
    st.plotly_chart(fig_map, use_container_width=True)

    # Login & Logout Times Table
    st.subheader("🕒 User Login Time & Logout Time")
    st.dataframe(pd.DataFrame(st.session_state.sessions), use_container_width=True)

elif st.session_state.page == "employee_portal":
    u = st.session_state.user
    top_l, top_r = st.columns([4, 1])
    top_l.success(f"Welcome **{u['name']}** ({u['city']}, {u['country']}) — Verified ✅")
    if top_r.button("Logout (Record Logout Time)", type="primary", use_container_width=True):
        _logout()

    t1, t2, t3, t4 = st.tabs(["📧 Mail Checking", "📎 Attach & Send Files", "📊 Typing in Sheet", "📄 Uploaded Files"])
    with t1:
        st.markdown("**Inbox**")
        st.info("Operations HQ: Daily Shift Inspection Reminder — Verify Line A & B metrics.")
        st.info("IT Security: Adaptive Auth Verified — Green sound confirmed.")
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

    with t2:
        st.markdown("Upload **PDF, Excel (.xlsx/.xls), Word (.docx/.doc), or PPT (.pptx/.ppt)** files:")
        up = st.file_uploader("Choose file", type=["pdf", "xlsx", "xls", "doc", "docx", "ppt", "pptx", "csv"])
        if up is not None and st.button("Attach & Send File", type="primary"):
            play_sound("valid")
            st.session_state.attachments.append({
                "File": up.name,
                "Size (KB)": round(len(up.getvalue()) / 1024, 1),
                "Uploaded By": u["name"],
                "Time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            })
            st.success(f"Attached `{up.name}` successfully!")

    with t3:
        st.markdown("Edit production cells directly below and click **Save Sheet**:")
        edited = st.data_editor(st.session_state.sheet_df, num_rows="dynamic", use_container_width=True)
        if st.button("Save Sheet", type="primary"):
            play_sound("valid")
            st.session_state.sheet_df = edited
            st.success("Sheet saved!")

    with t4:
        if st.session_state.attachments:
            st.dataframe(pd.DataFrame(st.session_state.attachments), use_container_width=True)
        else:
            st.info("No files attached yet. Upload PDF/Excel/Word/PPT in the Attach & Send Files tab.")
