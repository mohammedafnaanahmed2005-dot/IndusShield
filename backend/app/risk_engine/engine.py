"""Central Adaptive Risk Engine with configurable weights and hard security rules."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.core.config import settings


def evaluate_risk(
    face_similarity: Optional[float] = None,
    face_mismatch_confirmed: bool = False,
    multiple_people_detected: bool = False,
    camera_interrupted: bool = False,
    typing_anomaly_score: float = 0.0,
    device_anomaly_score: float = 0.0,
    location_anomaly_score: float = 0.0,
    session_behavior_score: float = 0.0,
) -> Dict[str, Any]:
    """Compute normalized 0-100 risk score, risk band, hard overrides & explanation.

    Weights (configurable):
      - Face verification: 35%
      - Typing anomaly:    25%
      - Device anomaly:    15%
      - Location anomaly:  15%
      - Session behaviour: 10%
    """
    weights = {
        "face": settings.RISK_WEIGHT_FACE,
        "typing": settings.RISK_WEIGHT_TYPING,
        "device": settings.RISK_WEIGHT_DEVICE,
        "location": settings.RISK_WEIGHT_LOCATION,
        "session": settings.RISK_WEIGHT_SESSION,
    }

    # Normalize face risk (0 = perfect match, 100 = complete mismatch)
    if face_similarity is not None:
        face_risk = max(0.0, min(100.0, (1.0 - float(face_similarity)) * 100.0))
    else:
        face_risk = 50.0 if face_mismatch_confirmed else 10.0

    typing_risk = max(0.0, min(100.0, float(typing_anomaly_score)))
    device_risk = max(0.0, min(100.0, float(device_anomaly_score)))
    location_risk = max(0.0, min(100.0, float(location_anomaly_score)))
    session_risk = max(0.0, min(100.0, float(session_behavior_score)))

    weighted_score = (
        face_risk * weights["face"]
        + typing_risk * weights["typing"]
        + device_risk * weights["device"]
        + location_risk * weights["location"]
        + session_risk * weights["session"]
    )
    score = round(min(100.0, max(0.0, weighted_score)), 1)

    explanations: List[str] = []
    hard_override = False
    otp_allowed = True
    action = "allow_access"
    requires_otp = False

    if face_risk >= 30:
        explanations.append(f"Elevated face verification risk ({face_risk:.1f}/100).")
    if typing_risk >= 40:
        explanations.append(f"Unusual typing behaviour detected ({typing_risk:.1f}/100).")
    if device_risk >= 40:
        explanations.append(f"Unrecognized or changed device fingerprint ({device_risk:.1f}/100).")
    if location_risk >= 40:
        explanations.append(f"Anomalous login location or impossible travel ({location_risk:.1f}/100).")
    if session_risk >= 40:
        explanations.append(f"Suspicious session behaviour signal ({session_risk:.1f}/100).")

    # Hard security rules override weighted score where required
    if face_mismatch_confirmed:
        score = max(score, 92.0)
        risk_level = "CRITICAL"
        action = "suspend_and_revoke_session"
        hard_override = True
        otp_allowed = False  # Confirmed face mismatch MUST NOT be overridden by Email OTP
        explanations.insert(0, "HARD RULE: Confirmed face mismatch — session suspended immediately; OTP cannot override identity failure.")
    elif multiple_people_detected:
        score = max(score, 76.0)
        risk_level = "HIGH"
        action = "reverify_identity_and_alert"
        hard_override = True
        explanations.insert(0, "HARD RULE: Multiple people detected in camera frame — identity reverification required.")
    elif camera_interrupted:
        score = max(score, 62.0)
        risk_level = "MEDIUM"
        action = "pause_sensitive_operations"
        explanations.insert(0, "Camera stream interrupted — sensitive operations paused until re-verified.")
    elif score >= 71.0:
        risk_level = "HIGH"
        action = "suspend_sensitive_ops_and_reverify"
        requires_otp = True
    elif score >= 31.0:
        risk_level = "MEDIUM"
        action = "require_email_otp"
        requires_otp = True
    else:
        risk_level = "LOW"
        action = "allow_and_monitor"
        if not explanations:
            explanations.append("All biometric, behavioural, device, and location signals are within normal baseline.")

    return {
        "risk_score": score,
        "risk_level": risk_level,
        "action": action,
        "requires_otp": requires_otp,
        "otp_allowed": otp_allowed,
        "hard_rule_override": hard_override,
        "components": {
            "face_risk": round(face_risk, 1),
            "typing_risk": round(typing_risk, 1),
            "device_risk": round(device_risk, 1),
            "location_risk": round(location_risk, 1),
            "session_risk": round(session_risk, 1),
        },
        "weights": weights,
        "explanation": " ".join(explanations),
    }
