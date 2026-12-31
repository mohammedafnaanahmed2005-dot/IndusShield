"""Pydantic v2 request and response schemas."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------- Auth ----------
class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=180, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=4)
    device_fingerprint: Optional[str] = None
    device_name: Optional[str] = None
    location_hint: Optional[str] = None  # For demo simulation: "hyderabad" | "hitec_city" | "rgia" | "unknown_foreign"


class RefreshRequest(BaseModel):
    refresh_token: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    session_id: str
    user: Dict[str, Any]
    requires_biometrics: bool = False
    risk_score: float = 0.0
    risk_level: str = "LOW"
    csrf_token: Optional[str] = None


# ---------- Employee Management ----------
class EmployeeCreateRequest(BaseModel):
    employee_id: str = Field(min_length=2, max_length=32)
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=180, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    department: str
    designation: str
    password: str = Field(min_length=8)
    biometric_consent: bool = False
    city: Optional[str] = Field(default="Hyderabad", max_length=80)
    baseline_wpm: Optional[float] = Field(default=45.0, ge=5, le=250)
    expected_typing_seconds: Optional[float] = Field(default=15.0, ge=2, le=180)


class EmployeeUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    department: Optional[str] = None
    designation: Optional[str] = None
    biometric_consent: Optional[bool] = None
    city: Optional[str] = Field(default=None, max_length=80)
    baseline_wpm: Optional[float] = Field(default=None, ge=5, le=250)
    expected_typing_seconds: Optional[float] = Field(default=None, ge=2, le=180)


class EmployeeStatusUpdate(BaseModel):
    status: str = Field(pattern="^(active|inactive|suspended)$")


# ---------- Face / Vision ----------
class FaceImageRequest(BaseModel):
    image_base64: str
    method: str = "webcam"
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    run_yolo: bool = True
    consent_confirmed: bool = True


# ---------- Typing Behaviour ----------
class TypingSample(BaseModel):
    wpm: float = Field(ge=0, le=300)
    avg_hold_ms: float = Field(ge=1, le=2000)
    avg_inter_key_ms: float = Field(ge=1, le=5000)
    rhythm_variance: float = Field(ge=0, le=2000)
    avg_pause_ms: float = Field(ge=0, le=10000)
    duration_seconds: Optional[float] = Field(default=None, ge=0.5, le=300)


class TypingCalibrateRequest(BaseModel):
    user_id: Optional[str] = None
    samples: List[TypingSample] = Field(min_length=1)


class TypingAnalyzeRequest(BaseModel):
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    sample: TypingSample


# ---------- Risk Engine ----------
class RiskEvaluateRequest(BaseModel):
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    face_similarity: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    face_mismatch_confirmed: bool = False
    multiple_people_detected: bool = False
    camera_interrupted: bool = False
    typing_anomaly_score: float = Field(default=0.0, ge=0.0, le=100.0)
    device_anomaly_score: float = Field(default=0.0, ge=0.0, le=100.0)
    location_anomaly_score: float = Field(default=0.0, ge=0.0, le=100.0)
    session_behavior_score: float = Field(default=0.0, ge=0.0, le=100.0)
    context: Optional[Dict[str, Any]] = None


# ---------- OTP ----------
class OTPSendRequest(BaseModel):
    session_id: Optional[str] = None
    user_id: Optional[str] = None
    purpose: str = "risk_challenge"
    expires_in_seconds: Optional[int] = Field(default=None, ge=10, le=600)


class OTPVerifyRequest(BaseModel):
    otp_id: Optional[str] = None
    session_id: Optional[str] = None
    code: str = Field(min_length=4, max_length=8)


class OTPTimeoutRequest(BaseModel):
    otp_id: Optional[str] = None
    session_id: Optional[str] = None
    reason: str = "unidentified_face_otp_timeout"
    email: Optional[str] = None
    captured_face_base64: Optional[str] = None


# ---------- Location ----------
class LocationLookupRequest(BaseModel):
    ip_address: Optional[str] = None
    demo_preset: Optional[str] = None  # "hyderabad" | "hitec_city" | "rgia" | "mumbai" | "london"
    user_id: Optional[str] = None
    session_id: Optional[str] = None


# ---------- Review / Incident ----------
class EventReviewRequest(BaseModel):
    admin_notes: Optional[str] = None
    review_status: str = Field(default="reviewed", pattern="^(open|reviewed|resolved)$")


# ---------- Employee Operations ----------
class TaskCompleteRequest(BaseModel):
    notes: Optional[str] = None
    checklist: Optional[List[Dict[str, Any]]] = None


class MaintenanceCreateRequest(BaseModel):
    machine_code: str
    machine_name: str
    issue_summary: str
    description: Optional[str] = None
    severity: str = Field(default="medium", pattern="^(low|medium|high|critical)$")


class DailyReportRequest(BaseModel):
    title: str
    summary: str
    shift: str = "Day Shift"
    units_produced: Optional[int] = 0
    safety_incidents: Optional[int] = 0
