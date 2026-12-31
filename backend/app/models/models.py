"""SQLAlchemy ORM models for all 15 tables in the platform."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.database.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# 1. users
class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    employee_id = Column(String(32), unique=True, nullable=True, index=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="employee", index=True)  # "admin" | "employee"
    department = Column(String(80), nullable=False, default="Production")
    designation = Column(String(100), nullable=False, default="Operator")
    status = Column(String(20), nullable=False, default="active")  # "active" | "inactive" | "suspended"
    biometric_consent = Column(Boolean, default=False, nullable=False)
    consent_timestamp = Column(DateTime(timezone=True), nullable=True)
    is_demo = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    face_profiles = relationship("FaceProfile", back_populates="user", cascade="all, delete-orphan")
    typing_profiles = relationship("TypingProfile", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("AuthSession", back_populates="user", cascade="all, delete-orphan")
    trusted_devices = relationship("TrustedDevice", back_populates="user", cascade="all, delete-orphan")


# 2. face_profiles
class FaceProfile(Base):
    __tablename__ = "face_profiles"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    encrypted_embedding = Column(Text, nullable=False)
    model_version = Column(String(64), default="opencv-hog-lbp-v1", nullable=False)
    enrollment_method = Column(String(20), default="webcam", nullable=False)  # "webcam" | "upload"
    quality_score = Column(Float, default=0.0, nullable=False)
    liveness_verified = Column(Boolean, default=False, nullable=False)
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    user = relationship("User", back_populates="face_profiles")


# 3. typing_profiles
class TypingProfile(Base):
    __tablename__ = "typing_profiles"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    baseline_wpm = Column(Float, nullable=False, default=45.0)
    avg_hold_ms = Column(Float, nullable=False, default=95.0)
    avg_inter_key_ms = Column(Float, nullable=False, default=120.0)
    rhythm_variance = Column(Float, nullable=False, default=18.0)
    avg_pause_ms = Column(Float, nullable=False, default=350.0)
    sample_count = Column(Integer, nullable=False, default=0)
    samples_json = Column(JSON, nullable=True)  # Numeric timing vectors only (NEVER typed text!)
    scaler_params = Column(JSON, nullable=True)
    active = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)

    user = relationship("User", back_populates="typing_profiles")


# 4. sessions
class AuthSession(Base):
    __tablename__ = "sessions"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    refresh_token_hash = Column(String(128), nullable=True, index=True)
    csrf_token = Column(String(64), nullable=True)
    ip_address = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)
    device_fingerprint = Column(String(128), nullable=True)
    location_label = Column(String(120), nullable=True)
    status = Column(String(24), default="active", nullable=False, index=True)  # active|pending_mfa|restricted|suspended|revoked|closed
    risk_score = Column(Float, default=0.0, nullable=False)
    risk_level = Column(String(20), default="LOW", nullable=False)  # LOW|MEDIUM|HIGH|CRITICAL
    face_verified = Column(Boolean, default=False, nullable=False)
    typing_verified = Column(Boolean, default=False, nullable=False)
    otp_verified = Column(Boolean, default=False, nullable=False)
    monitoring_active = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    last_seen_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)

    user = relationship("User", back_populates="sessions")


# 5. security_events
class SecurityEvent(Base):
    __tablename__ = "security_events"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id = Column(String(36), ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    event_type = Column(String(60), nullable=False, index=True)
    severity = Column(String(20), nullable=False, default="INFO", index=True)  # INFO|WARNING|HIGH|CRITICAL
    risk_score = Column(Float, default=0.0, nullable=False)
    face_similarity = Column(Float, nullable=True)
    typing_anomaly_score = Column(Float, nullable=True)
    location_anomaly_score = Column(Float, nullable=True)
    device_anomaly_score = Column(Float, nullable=True)
    ip_address = Column(String(64), nullable=True)
    location_label = Column(String(120), nullable=True)
    department = Column(String(80), nullable=True)
    description = Column(Text, nullable=False)
    explanation = Column(Text, nullable=True)
    action_taken = Column(String(80), nullable=True)
    reviewed = Column(Boolean, default=False, nullable=False)
    reviewed_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    admin_notes = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    timestamp = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)


# 6. otp_verifications
class OTPVerification(Base):
    __tablename__ = "otp_verifications"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    session_id = Column(String(36), ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    otp_hash = Column(String(128), nullable=False)
    salt = Column(String(64), nullable=False)
    purpose = Column(String(40), default="risk_challenge", nullable=False)
    status = Column(String(20), default="pending", nullable=False)  # pending|verified|failed|expired
    attempts = Column(Integer, default=0, nullable=False)
    delivery_channel = Column(String(32), default="smtp_or_sandbox", nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    verified_at = Column(DateTime(timezone=True), nullable=True)


# 7. admin_notifications
class AdminNotification(Base):
    __tablename__ = "admin_notifications"

    id = Column(String(36), primary_key=True, default=_uuid)
    event_id = Column(String(36), ForeignKey("security_events.id", ondelete="SET NULL"), nullable=True)
    title = Column(String(160), nullable=False)
    message = Column(Text, nullable=False)
    severity = Column(String(20), default="WARNING", nullable=False, index=True)
    is_read = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)


# 8. login_locations
class LoginLocation(Base):
    __tablename__ = "login_locations"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    session_id = Column(String(36), ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True, index=True)
    ip_address = Column(String(64), nullable=False)
    city = Column(String(80), nullable=False)
    region = Column(String(80), nullable=True)
    country = Column(String(80), nullable=False, default="India")
    location_label = Column(String(140), nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    distance_km = Column(Float, default=0.0, nullable=False)
    risk_score = Column(Float, default=0.0, nullable=False)
    status = Column(String(24), default="normal", nullable=False)  # normal|suspicious|blocked|previous
    provider = Column(String(40), default="hyderabad_demo", nullable=False)
    is_impossible_travel = Column(Boolean, default=False, nullable=False)
    is_demo = Column(Boolean, default=True, nullable=False)
    timestamp = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)


# 9. employee_tasks
class EmployeeTask(Base):
    __tablename__ = "employee_tasks"

    id = Column(String(36), primary_key=True, default=_uuid)
    assigned_to = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(160), nullable=False)
    description = Column(Text, nullable=True)
    category = Column(String(60), default="Daily Inspection", nullable=False)
    priority = Column(String(20), default="medium", nullable=False)
    status = Column(String(24), default="pending", nullable=False)  # pending|in_progress|completed
    checklist = Column(JSON, nullable=True)
    due_date = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


# 10. inventory
class InventoryItem(Base):
    __tablename__ = "inventory"

    id = Column(String(36), primary_key=True, default=_uuid)
    sku = Column(String(40), unique=True, nullable=False, index=True)
    name = Column(String(140), nullable=False)
    category = Column(String(80), nullable=False)
    quantity = Column(Integer, default=0, nullable=False)
    unit = Column(String(24), default="pcs", nullable=False)
    reorder_level = Column(Integer, default=20, nullable=False)
    location_bay = Column(String(60), default="Bay A-1", nullable=False)
    status = Column(String(24), default="in_stock", nullable=False)  # in_stock|low_stock|out_of_stock
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


# 11. maintenance_requests
class MaintenanceRequest(Base):
    __tablename__ = "maintenance_requests"

    id = Column(String(36), primary_key=True, default=_uuid)
    reported_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    machine_code = Column(String(60), nullable=False)
    machine_name = Column(String(140), nullable=False)
    issue_summary = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    severity = Column(String(20), default="medium", nullable=False)
    status = Column(String(24), default="open", nullable=False)  # open|in_progress|resolved
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False)


# 12. documents
class Document(Base):
    __tablename__ = "documents"

    id = Column(String(36), primary_key=True, default=_uuid)
    title = Column(String(160), nullable=False)
    doc_type = Column(String(40), default="SOP", nullable=False)  # SOP|Inspection|Safety|Production
    department = Column(String(80), default="All", nullable=False)
    allowed_role = Column(String(20), default="employee", nullable=False)
    file_name = Column(String(180), nullable=False)
    content_preview = Column(Text, nullable=True)
    uploaded_by = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)


# 13. incident_reports
class IncidentReport(Base):
    __tablename__ = "incident_reports"

    id = Column(String(36), primary_key=True, default=_uuid)
    incident_code = Column(String(32), unique=True, nullable=False, index=True)
    event_id = Column(String(36), ForeignKey("security_events.id", ondelete="SET NULL"), nullable=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    employee_id_ref = Column(String(32), nullable=True)
    employee_name = Column(String(120), nullable=True)
    session_id = Column(String(36), nullable=True, index=True)
    ip_address = Column(String(64), nullable=True)
    location_label = Column(String(140), nullable=True)
    face_result = Column(String(60), nullable=True)
    typing_anomaly_score = Column(Float, nullable=True)
    risk_score = Column(Float, default=0.0, nullable=False)
    otp_status = Column(String(32), default="not_required", nullable=False)
    incident_type = Column(String(64), nullable=False)
    severity = Column(String(20), nullable=False, index=True)
    action_taken = Column(String(120), nullable=False)
    review_status = Column(String(24), default="open", nullable=False)  # open|reviewed|resolved
    admin_notes = Column(Text, nullable=True)
    is_demo = Column(Boolean, default=False, nullable=False)
    timestamp = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)


# 14. audit_logs (immutable administrative & operational trail)
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(String(36), primary_key=True, default=_uuid)
    actor_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    actor_role = Column(String(20), nullable=True)
    action = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(60), nullable=True)
    resource_id = Column(String(64), nullable=True)
    details = Column(JSON, nullable=True)
    ip_address = Column(String(64), nullable=True)
    timestamp = Column(DateTime(timezone=True), default=_utcnow, nullable=False, index=True)


# 15. trusted_devices
class TrustedDevice(Base):
    __tablename__ = "trusted_devices"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    device_fingerprint = Column(String(128), nullable=False, index=True)
    device_name = Column(String(120), nullable=False)
    browser = Column(String(80), nullable=True)
    os = Column(String(80), nullable=True)
    is_trusted = Column(Boolean, default=True, nullable=False)
    last_used_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_utcnow, nullable=False)

    user = relationship("User", back_populates="trusted_devices")


Index("ix_security_events_sev_ts", SecurityEvent.severity, SecurityEvent.timestamp)
Index("ix_incident_reports_sev_ts", IncidentReport.severity, IncidentReport.timestamp)
