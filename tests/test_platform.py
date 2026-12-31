"""End-to-end automated test suite covering auth, RBAC, AI engines, OTP, location, and employee portal."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

# Use isolated test SQLite DB
os.environ["DATABASE_URL"] = f"sqlite:///{(ROOT / 'tests' / 'test_industrial_auth.db').as_posix()}"

import pytest
from fastapi.testclient import TestClient

from app.behavior.typing_engine import typing_engine
from app.face_recognition.engine import face_engine
from app.location.provider import haversine_km, location_service
from app.main import app
from app.risk_engine.engine import evaluate_risk


@pytest.fixture(scope="module")
def client():
    test_db = ROOT / "tests" / "test_industrial_auth.db"
    if test_db.exists():
        test_db.unlink()
    with TestClient(app) as c:
        yield c
    if test_db.exists():
        try:
            test_db.unlink()
        except Exception:
            pass


def _admin_headers(client: TestClient) -> dict:
    r = client.post("/api/auth/admin/login", json={
        "email": "admin@industrial-mfg.local",
        "password": "Admin@12345",
    })
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _emp_login(client: TestClient, location_hint: str = "hyderabad") -> dict:
    # Ensure test employee exists (since demo employees are no longer auto-seeded)
    admin_headers = _admin_headers(client)
    client.post(
        "/api/admin/employees",
        json={
            "employee_id": "EMP-TEST-1",
            "full_name": "Test Operator",
            "email": "test.operator@industrial-mfg.local",
            "department": "Production",
            "designation": "Operator",
            "city": "Hyderabad",
            "password": "Employee@12345",
            "biometric_consent": True,
            "baseline_wpm": 45,
            "expected_typing_seconds": 15,
        },
        headers=admin_headers,
    )
    r = client.post("/api/auth/employee/login", json={
        "email": "test.operator@industrial-mfg.local",
        "password": "Employee@12345",
        "location_hint": location_hint,
    })
    assert r.status_code == 200, r.text
    return r.json()


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "healthy"


def test_scenario_6_admin_login_and_analytics(client):
    headers = _admin_headers(client)
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "admin"

    analytics = client.get("/api/admin/analytics/overview", headers=headers)
    assert analytics.status_code == 200
    data = analytics.json()
    assert data["kpis"]["total_employees"] >= 0


def test_rbac_blocks_employee_from_admin(client):
    emp = _emp_login(client)
    headers = {"Authorization": f"Bearer {emp['access_token']}"}
    r = client.get("/api/admin/employees", headers=headers)
    assert r.status_code == 403


def test_scenario_2_face_mismatch_hard_rule():
    risk = evaluate_risk(face_similarity=0.35, face_mismatch_confirmed=True)
    assert risk["risk_level"] == "CRITICAL"
    assert risk["otp_allowed"] is False
    assert risk["hard_rule_override"] is True
    assert risk["risk_score"] >= 92.0


def test_scenario_9_multiple_people_hard_rule():
    risk = evaluate_risk(face_similarity=0.88, multiple_people_detected=True)
    assert risk["risk_level"] == "HIGH"
    assert risk["hard_rule_override"] is True


def test_scenario_8_camera_interruption():
    risk = evaluate_risk(camera_interrupted=True)
    assert risk["action"] == "pause_sensitive_operations"


def test_scenario_3_typing_anomaly_detection():
    baseline_samples = [
        {"wpm": 45, "avg_hold_ms": 95, "avg_inter_key_ms": 120, "rhythm_variance": 14, "avg_pause_ms": 320},
        {"wpm": 47, "avg_hold_ms": 98, "avg_inter_key_ms": 118, "rhythm_variance": 15, "avg_pause_ms": 310},
        {"wpm": 44, "avg_hold_ms": 92, "avg_inter_key_ms": 122, "rhythm_variance": 13, "avg_pause_ms": 330},
        {"wpm": 46, "avg_hold_ms": 94, "avg_inter_key_ms": 119, "rhythm_variance": 14, "avg_pause_ms": 315},
    ]
    baseline = typing_engine.compute_baseline(baseline_samples)
    normal = typing_engine.analyze(baseline_samples[0], baseline)
    anomalous = typing_engine.analyze(
        {"wpm": 105, "avg_hold_ms": 42, "avg_inter_key_ms": 48, "rhythm_variance": 62, "avg_pause_ms": 90},
        baseline,
    )
    assert anomalous["anomaly_score"] > normal["anomaly_score"]
    assert anomalous["is_anomaly"] is True


def test_scenario_5_location_haversine_and_demo():
    # Hyderabad HQ to HITEC City ≈ 13.3 km
    dist = haversine_km(17.3850, 78.4867, 17.4435, 78.3772)
    assert 10.0 < dist < 18.0
    res = location_service.lookup(demo_preset="london", prev_lat=17.3850, prev_lon=78.4867, hours_since_prev=1.0)
    assert res["is_impossible_travel"] is True
    assert res["status"] == "blocked"


def test_cosine_similarity():
    assert face_engine.cosine_similarity([1, 0, 0], [1, 0, 0]) == 1.0
    assert face_engine.cosine_similarity([1, 0, 0], [0, 1, 0]) == 0.0


def test_scenario_4_otp_flow_never_leaks_code(client):
    emp = _emp_login(client)
    headers = {"Authorization": f"Bearer {emp['access_token']}"}
    sent = client.post("/api/security/otp/send", json={"session_id": emp["session_id"]}, headers=headers)
    assert sent.status_code == 200
    body = sent.json()
    assert "code" not in body
    assert "otp_code" not in body
    wrong = client.post(
        "/api/security/otp/verify",
        json={"otp_id": body["otp_id"], "session_id": emp["session_id"], "code": "000000"},
        headers=headers,
    )
    assert wrong.status_code == 401


def test_scenario_7_employee_task_completion_and_reports(client):
    emp = _emp_login(client)
    emp_headers = {"Authorization": f"Bearer {emp['access_token']}"}
    admin_headers = _admin_headers(client)

    # Confirm registered city appears on Admin Location Intelligence map
    loc_map = client.get("/api/admin/locations/map", headers=admin_headers)
    assert loc_map.status_code == 200
    cities = [m["city"] for m in loc_map.json()["markers"]]
    assert "Hyderabad" in cities

    # Registered user logging in from a different city/address must be BLOCKED (403)
    wrong_city = client.post("/api/auth/employee/login", json={
        "email": "test.operator@industrial-mfg.local",
        "password": "Employee@12345",
        "location_hint": "london",
    })
    assert wrong_city.status_code == 403

    csv_r = client.get("/api/admin/security/reports/export/csv", headers=admin_headers)
    assert csv_r.status_code == 200
    assert "Incident Code" in csv_r.text

    pdf_r = client.get("/api/admin/security/reports/export/pdf", headers=admin_headers)
    assert pdf_r.status_code == 200
    assert pdf_r.content.startswith(b"%PDF")

    # Submit a maintenance request and verify employee portal works
    maint = client.post("/api/employee/maintenance", json={
        "machine_code": "CNC-01",
        "machine_name": "Test Mill",
        "issue_summary": "Routine check",
        "severity": "low",
    }, headers=emp_headers)
    assert maint.status_code == 200


def test_admin_registered_employee_shows_in_login_and_typing_seconds(client):
    admin_headers = _admin_headers(client)
    create = client.post(
        "/api/admin/employees",
        json={
            "employee_id": "EMP-9001",
            "full_name": "Kiran Patel",
            "email": "kiran.patel@industrial-mfg.local",
            "department": "Production",
            "designation": "Operator",
            "password": "StrongPassword@123",
            "biometric_consent": True,
            "baseline_wpm": 62,
            "expected_typing_seconds": 10,
        },
        headers=admin_headers,
    )
    assert create.status_code == 201, create.text

    reg_list = client.get("/api/auth/registered-employees")
    assert reg_list.status_code == 200
    emails = [u["email"] for u in reg_list.json()]
    assert "kiran.patel@industrial-mfg.local" in emails
    kiran = next(u for u in reg_list.json() if u["email"] == "kiran.patel@industrial-mfg.local")
    assert kiran["baseline_wpm"] == 62
    assert kiran["expected_typing_seconds"] == 10

    login = client.post("/api/auth/employee/login", json={
        "email": "kiran.patel@industrial-mfg.local",
        "password": "StrongPassword@123",
    })
    assert login.status_code == 200
    emp_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    sid = login.json()["session_id"]

    # Exceeding admin-configured 10s typing limit triggers anomaly
    slow = client.post("/api/behavior/typing/analyze", json={
        "session_id": sid,
        "sample": {
            "wpm": 60,
            "avg_hold_ms": 95,
            "avg_inter_key_ms": 110,
            "rhythm_variance": 15,
            "avg_pause_ms": 300,
            "duration_seconds": 28.0,
        },
    }, headers=emp_headers)
    assert slow.status_code == 200
    assert slow.json()["is_anomaly"] is True
    assert slow.json()["expected_typing_seconds"] == 10.0

    # 30-second OTP timeout blocks the session immediately
    sent = client.post("/api/security/otp/send", json={
        "session_id": sid,
        "purpose": "unidentified_face_challenge",
        "expires_in_seconds": 30,
    }, headers=emp_headers)
    assert sent.status_code == 200
    assert sent.json()["expires_in_seconds"] == 30

    timeout = client.post("/api/security/otp/timeout", json={
        "otp_id": sent.json()["otp_id"],
        "session_id": sid,
    }, headers=emp_headers)
    assert timeout.status_code == 200
    assert timeout.json()["blocked"] is True

    # Test complete admin registration -> employee login -> OTP send -> OTP verify flow
    reg2 = client.post(
        "/api/admin/employees",
        json={
            "employee_id": "EMP-9002",
            "full_name": "Flow Tester",
            "email": "flow.tester@industrial-mfg.local",
            "department": "IT Security",
            "designation": "Analyst",
            "city": "Hyderabad",
            "password": "FlowPassword@123",
            "biometric_consent": True,
            "baseline_wpm": 50,
            "expected_typing_seconds": 15,
        },
        headers=admin_headers,
    )
    assert reg2.status_code == 201
    login2 = client.post("/api/auth/employee/login", json={
        "email": "Flow.Tester@industrial-mfg.local",
        "password": "FlowPassword@123",
        "location_hint": "auto",
    })
    assert login2.status_code == 200, login2.text
    h2 = {"Authorization": f"Bearer {login2.json()['access_token']}"}
    sid2 = login2.json()["session_id"]

    otp_s = client.post("/api/security/otp/send", json={
        "session_id": sid2,
        "purpose": "login_otp",
        "expires_in_seconds": 30,
    }, headers=h2)
    assert otp_s.status_code == 200
    assert otp_s.json()["expires_in_seconds"] == 30
    code = otp_s.json().get("sandbox_otp")
    assert code is not None

    otp_v = client.post("/api/security/otp/verify", json={
        "otp_id": otp_s.json()["otp_id"],
        "session_id": sid2,
        "code": code,
    }, headers=h2)
    assert otp_v.status_code == 200
    assert otp_v.json()["status"] == "verified"

    # Unregistered email must return UNREGISTERED_USER
    unreg = client.post("/api/auth/employee/login", json={
        "email": "nobody@industrial-mfg.local",
        "password": "AnyPassword@123",
    })
    assert unreg.status_code == 401
    assert "UNREGISTERED_USER:" in unreg.json()["detail"]

    # Admin can deactivate and permanently delete employee
    deact = client.patch(f"/api/admin/employees/{create.json()['id']}/status", json={"status": "inactive"}, headers=admin_headers)
    assert deact.status_code == 200
    assert deact.json()["status"] == "inactive"

    deleted = client.delete(f"/api/admin/employees/{create.json()['id']}", headers=admin_headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted_user_id"] == create.json()["id"]


def test_streamlit_helpers_and_cascade_fallback(monkeypatch):
    """Test Streamlit admin auth, face byte handling, and missing-cascade fallback."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("streamlit_app_mod", str(ROOT / "streamlit_app" / "app.py"))
    assert spec and spec.loader
    st_app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(st_app)

    # 1. Valid & invalid admin credentials
    assert st_app._verify_admin_credentials("admin@industrial-mfg.local", "Admin@12345") is True
    assert st_app._verify_admin_credentials("admin@industrial-mfg.local", "WrongPass") is False
    assert st_app._verify_admin_credentials("other@example.com", "Admin@12345") is False

    # 2. Invalid / empty image handling
    assert st_app.analyze_face_bytes(b"")["ok"] is False
    assert st_app.analyze_face_bytes(b"not-an-image")["ok"] is False

    # 3. Missing cascade XML fallback does not crash
    import cv2
    import numpy as np
    blank = np.zeros((240, 320, 3), dtype=np.uint8)
    _, buf = cv2.imencode(".jpg", blank)
    monkeypatch.setattr(st_app, "_load_cascades", lambda: (None, None, None))
    res = st_app.analyze_face_bytes(buf.tobytes())
    assert res["ok"] is True
    assert len(res["embedding"]) == 128

    # 4. Registered employee lookup vs unregistered user (must NOT send OTP)
    employees = [
        {"id": "EMP-US-01", "name": "Emily Carter", "email": "emily.carter@industrial-mfg.local", "password": "Employee@12345", "status": "active"},
    ]
    assert st_app._find_registered_employee("emily.carter@industrial-mfg.local", employees) is not None
    assert st_app._find_registered_employee("EMP-US-01", employees) is not None
    assert st_app._find_registered_employee("unknown@example.com", employees) is None

    # 5. OTP generation, hashing, valid verification, and single-use invalidation
    rate_limits = {}
    ok, ch, msg = st_app.create_otp_challenge(employees[0], "employee", rate_limits, now_ts=1000.0)
    assert ok is True and ch is not None
    raw_code = ch["_test_only_code"]
    assert raw_code and raw_code not in msg  # Never expose OTP in message

    # Wrong OTP decrements attempts, 3rd wrong attempt invalidates
    v1, _ = st_app.verify_otp_challenge(ch, "000000", now_ts=1010.0)
    assert v1 is False and ch["attempts"] == 1
    v2, _ = st_app.verify_otp_challenge(ch, "111111", now_ts=1020.0)
    assert v2 is False and ch["attempts"] == 2
    v3, lock_msg = st_app.verify_otp_challenge(ch, "222222", now_ts=1030.0)
    assert v3 is False and ch["used"] is True
    assert "Maximum" in lock_msg

    # Valid OTP succeeds and invalidates afterwards
    ok2, ch2, _ = st_app.create_otp_challenge(employees[0], "employee", rate_limits, now_ts=1100.0)
    assert ok2 is True
    v_ok, _ = st_app.verify_otp_challenge(ch2, ch2["_test_only_code"], now_ts=1120.0)
    assert v_ok is True and ch2["used"] is True
    v_reuse, _ = st_app.verify_otp_challenge(ch2, ch2["_test_only_code"], now_ts=1125.0)
    assert v_reuse is False

    # 6. Expired OTP rejected
    ok3, ch3, _ = st_app.create_otp_challenge(employees[0], "employee", rate_limits, now_ts=1200.0, ttl_seconds=300)
    assert ok3 is True
    v_exp, exp_msg = st_app.verify_otp_challenge(ch3, ch3["_test_only_code"], now_ts=1501.0)
    assert v_exp is False and "expired" in exp_msg.lower()

    # 7. Resend cooldown (60s) and rate limit (5 per 5 min)
    can_early, wait_s = st_app.can_resend_otp(ch3, now_ts=1220.0)
    assert can_early is False and wait_s == 40
    can_later, _ = st_app.can_resend_otp(ch3, now_ts=1261.0)
    assert can_later is True

    rl = {}
    for i in range(5):
        s_ok, _, _ = st_app.create_otp_challenge(employees[0], "employee", rl, now_ts=2000.0 + i)
        assert s_ok is True
    s_blocked, _, rl_msg = st_app.create_otp_challenge(employees[0], "employee", rl, now_ts=2010.0)
    assert s_blocked is False and "Too many" in rl_msg
