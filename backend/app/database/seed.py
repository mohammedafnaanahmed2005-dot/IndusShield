"""Idempotent seeder: Admin + 4 USA users + 2 Hyderabad users with login/logout history & tasks."""
from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.models import (
    AuditLog,
    AuthSession,
    Document,
    EmployeeTask,
    InventoryItem,
    LoginLocation,
    SecurityEvent,
    TypingProfile,
    User,
)

# 4 USA users + 2 Hyderabad users
SEEDED_USERS = [
    ("EMP-US-01", "Emily Carter", "emily.carter@industrial-mfg.local", "Production", "Plant Manager", "New York", "NY", "USA", 40.7128, -74.0060, "198.51.100.14", 52.0, 15.0),
    ("EMP-US-02", "Michael Rivera", "michael.rivera@industrial-mfg.local", "IT Security", "Cloud Security Lead", "San Francisco", "CA", "USA", 37.7749, -122.4194, "198.51.100.28", 64.0, 12.0),
    ("EMP-US-03", "Hannah Brooks", "hannah.brooks@industrial-mfg.local", "Quality Control", "QA Engineer", "Austin", "TX", "USA", 30.2672, -97.7431, "203.0.113.42", 48.0, 16.0),
    ("EMP-US-04", "David Kim", "david.kim@industrial-mfg.local", "Maintenance", "Robotics Specialist", "Chicago", "IL", "USA", 41.8781, -87.6298, "203.0.113.75", 50.0, 15.0),
    ("EMP-IN-01", "Arjun Reddy", "arjun.reddy@industrial-mfg.local", "Production", "Operations Lead", "Hyderabad", "Telangana", "India", 17.3850, 78.4867, "103.21.125.10", 45.0, 15.0),
    ("EMP-IN-02", "Priya Sharma", "priya.sharma@industrial-mfg.local", "Inventory", "Supply Chain Lead", "HITEC City, Hyderabad", "Telangana", "India", 17.4435, 78.3772, "103.21.125.44", 55.0, 14.0),
]


def seed_database(db: Session) -> None:
    """Idempotent seeder: only initializes admin & sample data if not already seeded."""
    admin = db.query(User).filter(User.email == "admin@industrial-mfg.local").first()
    if admin is not None:
        # Already seeded — do not overwrite or append duplicate audit logs on cold starts
        return

    now = datetime.now(timezone.utc)
    admin = User(
        employee_id="ADM-0001",
        full_name="Admin",
        email="admin@industrial-mfg.local",
        password_hash=hash_password("Admin@12345"),
        role="admin",
        department="IT Security",
        designation="Chief Security Officer",
        status="active",
        biometric_consent=False,
        is_demo=False,
    )
    db.add(admin)
    db.flush()

    emp_hash = hash_password("Employee@12345")
    rng = random.Random(2026)

    for idx, (emp_id, name, email, dept, desig, city, region, country, lat, lon, ip, wpm, secs) in enumerate(SEEDED_USERS):
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            continue
        user = User(
            employee_id=emp_id,
            full_name=name,
            email=email,
            password_hash=emp_hash,
            role="employee",
            department=dept,
            designation=desig,
            status="active",
            biometric_consent=True,
            consent_timestamp=now - timedelta(days=10),
            is_demo=True,
        )
        db.add(user)
        db.flush()

        avg_iki = round(max(45.0, min(400.0, 12000.0 / max(wpm * 2.0, 10.0))), 1)
        avg_hold = round(avg_iki * 0.78, 1)
        db.add(TypingProfile(
            user_id=user.id,
            baseline_wpm=wpm,
            avg_hold_ms=avg_hold,
            avg_inter_key_ms=avg_iki,
            rhythm_variance=15.0,
            avg_pause_ms=300.0,
            sample_count=3,
            samples_json=[
                {"wpm": wpm, "avg_hold_ms": avg_hold, "avg_inter_key_ms": avg_iki, "rhythm_variance": 15.0, "avg_pause_ms": 300.0}
            ],
            scaler_params={"expected_typing_seconds": secs, "city": city},
            active=True,
        ))

        # Historical login/logout sessions across past year for daily/weekly/monthly/yearly charts
        for d_off in [0, 1, 2, 4, 8, 16, 40, 90, 180, 300]:
            login_ts = now - timedelta(days=d_off, hours=rng.randint(1, 10))
            dur_mins = rng.randint(25, 190)
            logout_ts = login_ts + timedelta(minutes=dur_mins)
            sess = AuthSession(
                user_id=user.id,
                ip_address=ip,
                user_agent="Mozilla/5.0 IndusShield-Client",
                location_label=f"{city}, {country}",
                status="closed" if d_off > 0 or idx > 1 else "active",
                risk_score=round(rng.uniform(6.0, 22.0), 1),
                risk_level="LOW",
                face_verified=True,
                typing_verified=True,
                otp_verified=False,
                monitoring_active=(d_off == 0 and idx <= 1),
                created_at=login_ts,
                last_seen_at=logout_ts if d_off > 0 else now,
                expires_at=login_ts + timedelta(days=7),
            )
            db.add(sess)
            db.flush()

            db.add(SecurityEvent(
                user_id=user.id,
                session_id=sess.id,
                event_type="LOGIN_SUCCESS",
                severity="INFO",
                risk_score=sess.risk_score,
                face_similarity=round(rng.uniform(0.76, 0.94), 3),
                typing_anomaly_score=round(rng.uniform(6.0, 20.0), 1),
                location_anomaly_score=round(rng.uniform(4.0, 14.0), 1),
                ip_address=ip,
                location_label=f"{city}, {country}",
                department=dept,
                description=f"{name} signed in from {city}, {country}.",
                action_taken="allow_and_monitor",
                is_demo=True,
                timestamp=login_ts,
            ))

        # Pin user's city on the global USA + India map
        db.add(LoginLocation(
            user_id=user.id,
            ip_address=ip,
            city=city,
            region=region,
            country=country,
            location_label=f"{city}, {country} ({emp_id})",
            latitude=lat,
            longitude=lon,
            distance_km=0.0,
            risk_score=8.0,
            status="normal",
            provider="seeded_demo",
            is_impossible_travel=False,
            is_demo=True,
        ))

        # Seed workplace tasks for each employee
        for title, cat, prio in [
            ("Daily Mail Checking & Escalations", "Mail Checking", "high"),
            ("Send Shift Report Files to Supervisor", "Sending Files", "medium"),
            ("Update Production Sheet Metrics", "Typing in Sheet", "high"),
            ("Attach Inspection PDF / Excel / Word / PPT", "Document Upload", "medium"),
        ]:
            db.add(EmployeeTask(
                assigned_to=user.id,
                title=title,
                description=f"{cat} task assigned to {name} ({city}).",
                category=cat,
                priority=prio,
                status="pending",
                due_date=now + timedelta(hours=12),
            ))

    if db.query(InventoryItem).count() == 0:
        for sku, name, cat, qty, unit, reorder, bay, st in [
            ("RAW-AL-001", "Aluminum Alloy Sheets (6061)", "Raw Material", 340, "sheets", 100, "Bay A-1", "in_stock"),
            ("CMP-BR-014", "Precision Ball Bearings (SKF-6205)", "Components", 18, "pcs", 40, "Bay B-3", "low_stock"),
            ("SAF-GL-005", "Cut-Resistant Safety Gloves", "PPE", 14, "boxes", 20, "Bay E-4", "low_stock"),
        ]:
            db.add(InventoryItem(sku=sku, name=name, category=cat, quantity=qty, unit=unit, reorder_level=reorder, location_bay=bay, status=st))

    if db.query(Document).count() == 0:
        db.add(Document(
            title="SEC-09: Adaptive Auth & Biometric Policy",
            doc_type="Safety",
            department="IT Security",
            allowed_role="employee",
            file_name="SEC-09-Biometric-Policy.pdf",
            content_preview="Adaptive authentication rules for USA & Hyderabad plants.",
            uploaded_by=admin.id,
        ))

    db.add(AuditLog(
        actor_id=admin.id,
        actor_role="admin",
        action="SEED_USA_HYDERABAD_USERS",
        resource_type="database",
        details={"usa_users": 4, "hyderabad_users": 2},
    ))
    db.commit()
