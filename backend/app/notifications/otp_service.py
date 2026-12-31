"""Email OTP & Admin Security Alert service (SMTP with safe local sandbox)."""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

logger = logging.getLogger("industrial_auth.notifications")


def send_email(to_email: str, subject: str, body: str) -> bool:
    """Send an email via SMTP when configured. Returns True if sent via SMTP."""
    if not settings.SMTP_HOST or not settings.SMTP_USER:
        # Intentionally do NOT log body content so OTPs never appear in logs
        logger.info("SMTP not configured; email delivery queued in local sandbox mode for subject='%s'", subject)
        return False
    try:
        msg = EmailMessage()
        msg["From"] = settings.SMTP_FROM
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.set_content(body)
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=6) as server:
            if settings.SMTP_USE_TLS:
                server.starttls()
            if settings.SMTP_PASSWORD:
                server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            server.send_message(msg)
        return True
    except Exception as exc:
        logger.warning("SMTP send failed: %s", type(exc).__name__)
        return False


def send_otp_email(to_email: str, full_name: str, otp_code: str) -> str:
    """Send an OTP code via email. Never logs the OTP value."""
    subject = "Industrial Auth Security — One-Time Verification Code"
    body = (
        f"Hello {full_name},\n\n"
        f"A step-up security verification was triggered on your account.\n"
        f"Your one-time verification code is: {otp_code}\n\n"
        f"This code expires in {settings.OTP_EXPIRE_MINUTES} minutes.\n"
        f"If you did not attempt to sign in, contact IT Security immediately.\n"
    )
    sent = send_email(to_email, subject, body)
    return "smtp" if sent else "smtp_sandbox"


def send_admin_alert_email(title: str, details: str) -> bool:
    """Notify administrator of critical security incidents."""
    subject = f"[CRITICAL SECURITY ALERT] {title}"
    body = (
        f"Industrial Adaptive Authentication & AI Security Intelligence Platform\n\n"
        f"Alert: {title}\n\n"
        f"{details}\n\n"
        f"Please review the incident in the Security Operations Centre dashboard."
    )
    return send_email(settings.ADMIN_ALERT_EMAIL, subject, body)
