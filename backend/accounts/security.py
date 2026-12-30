"""Security, Fernet file encryption, and IPv4-first Gmail SMTP OTP delivery."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import smtplib
import socket
import ssl
import sys
from datetime import datetime, timedelta, timezone as datetime_timezone
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from pathlib import Path
from typing import Tuple

from cryptography.fernet import Fernet
from django.conf import settings
import jwt

ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".txt", ".csv"}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024


def get_fernet() -> Fernet:
    env_key = os.environ.get("THANAL_FERNET_KEY", "").strip()
    if env_key:
        return Fernet(env_key.encode("ascii"))
    key_path: Path = settings.THANAL_FERNET_KEY_PATH
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if key_path.exists():
        return Fernet(key_path.read_bytes().strip())
    key = Fernet.generate_key()
    key_path.write_bytes(key)
    return Fernet(key)


def store_encrypted_file(raw_bytes: bytes, orig_filename: str) -> Tuple[str, str, str]:
    settings.THANAL_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    base = Path(orig_filename or "document").name
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")[:100] or "document"
    sha_plain = hashlib.sha256(raw_bytes).hexdigest()
    encrypted = get_fernet().encrypt(raw_bytes)
    stored_name = f"{secrets.token_hex(16)}.enc"
    (settings.THANAL_UPLOADS_DIR / stored_name).write_bytes(encrypted)
    return stored_name, safe_name, sha_plain


def read_encrypted_file(stored_name: str) -> bytes:
    safe_stored = Path(stored_name).name
    path = (settings.THANAL_UPLOADS_DIR / safe_stored).resolve()
    if path.parent != settings.THANAL_UPLOADS_DIR.resolve() or not path.exists():
        raise FileNotFoundError("Document file not found")
    return get_fernet().decrypt(path.read_bytes())


def delete_encrypted_file(stored_name: str) -> None:
    safe_stored = Path(stored_name).name
    path = (settings.THANAL_UPLOADS_DIR / safe_stored).resolve()
    if path.parent == settings.THANAL_UPLOADS_DIR.resolve() and path.exists():
        try:
            path.unlink()
        except OSError:
            pass


def generate_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(target: str, purpose: str, code: str) -> str:
    key = settings.SECRET_KEY.encode("utf-8")
    msg = f"{target.strip().lower()}|{purpose}|{code}".encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_session_token() -> Tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def create_jwt_pair(user) -> dict:
    now = datetime.now(datetime_timezone.utc)
    access_exp = now + timedelta(minutes=settings.THANAL_JWT_ACCESS_MINUTES)
    refresh_exp = now + timedelta(days=settings.THANAL_JWT_REFRESH_DAYS)
    base = {"sub": str(user.id), "role": user.role, "email": user.email or ""}
    access = jwt.encode(
        {**base, "type": "access", "iat": now, "exp": access_exp},
        settings.THANAL_JWT_SECRET,
        algorithm="HS256",
    )
    refresh = jwt.encode(
        {**base, "type": "refresh", "iat": now, "exp": refresh_exp},
        settings.THANAL_JWT_SECRET,
        algorithm="HS256",
    )
    return {
        "access": access,
        "refresh": refresh,
        "access_expires_in": settings.THANAL_JWT_ACCESS_MINUTES * 60,
    }


def decode_jwt(token: str, expected_type: str = "access") -> dict:
    payload = jwt.decode(token, settings.THANAL_JWT_SECRET, algorithms=["HS256"])
    if payload.get("type") != expected_type:
        raise jwt.InvalidTokenError("Unexpected token type.")
    return payload


def normalize_mobile(mobile: str) -> str:
    return re.sub(r"\D+", "", mobile or "")


def _send_via_port(smtp_host: str, port: int, smtp_user: str, smtp_pass: str, msg: EmailMessage) -> None:
    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(smtp_host, 465, timeout=15, context=ctx) as s:
            s.ehlo()
            s.login(smtp_user, smtp_pass)
            s.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, port, timeout=15) as s:
            s.ehlo()
            s.starttls(context=ctx)
            s.ehlo()
            s.login(smtp_user, smtp_pass)
            s.send_message(msg)


def send_otp_email(target: str, purpose: str, code: str) -> Tuple[bool, str]:
    smtp_host = os.environ.get("THANAL_SMTP_HOST", "").strip()
    if not smtp_host or "@" not in target:
        return False, "THANAL_SMTP_HOST is not configured or target is not an email."
    smtp_port = int(os.environ.get("THANAL_SMTP_PORT", "465") or "465")
    smtp_user = os.environ.get("THANAL_SMTP_USER", "").strip()
    smtp_pass = os.environ.get("THANAL_SMTP_PASS", "").replace(" ", "").strip()
    smtp_from = os.environ.get("THANAL_SMTP_FROM", "").strip() or smtp_user or "no-reply@thanal.app"
    if not smtp_user or not smtp_pass:
        return False, "THANAL_SMTP_USER or THANAL_SMTP_PASS is missing."

    purpose_label = {
        "register": "Account Verification",
        "login": "One-Time Sign-In Verification",
        "reset": "Password Reset",
    }.get(purpose, purpose.title())
    msg = EmailMessage()
    msg["Subject"] = f"Thanal – {purpose_label} Code: {code}"
    msg["From"] = smtp_from
    msg["To"] = target
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=smtp_user.split("@")[-1] if "@" in smtp_user else None)
    msg.set_content(f"Your Thanal verification code is {code}. Valid for 5 minutes.")
    msg.add_alternative(
        f'<div style="font-family:system-ui,sans-serif;max-width:480px;margin:0 auto;padding:24px;'
        f'border:1px solid #cbd8d3;border-radius:10px">'
        f'<h2 style="margin:0 0 8px;color:#0f4c45">തണൽ Thanal</h2>'
        f'<p style="color:#4d625c">{purpose_label}</p>'
        f'<div style="font-size:32px;font-weight:800;letter-spacing:6px;text-align:center;'
        f'padding:14px;background:#eef3f1;border-radius:8px;color:#0f4c45">{code}</div>'
        f'<p style="font-size:13px;color:#4d625c">Expires in 5 minutes. Do not share this code.</p></div>',
        subtype="html",
    )

    ports_to_try = [smtp_port, 587 if smtp_port == 465 else 465]
    last_err = ""
    for port in ports_to_try:
        try:
            _send_via_port(smtp_host, port, smtp_user, smtp_pass, msg)
            sys.stderr.write(f"[thanal][otp:email] Delivered via {smtp_host}:{port} to {target} ({purpose})\n")
            return True, ""
        except Exception as exc:
            last_err = f"{type(exc).__name__} (port {port}): {exc}"
            sys.stderr.write(f"[thanal] SMTP OTP attempt failed on {smtp_host}:{port}: {last_err}\n")
    return False, last_err
