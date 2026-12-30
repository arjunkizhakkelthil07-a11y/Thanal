"""RazorpayX payout helper using Python stdlib (no extra dependencies required)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import urllib.error
import urllib.request
import uuid
from django.conf import settings

from accounts.security import get_fernet

RAZORPAY_API_BASE = "https://api.razorpay.com/v1"


class RazorpayXError(RuntimeError):
    """Raised when RazorpayX returns an error or cannot be reached."""


def _basic_auth_header() -> str:
    raw = f"{settings.RAZORPAYX_KEY_ID}:{settings.RAZORPAYX_KEY_SECRET}".encode("utf-8")
    return "Basic " + base64.b64encode(raw).decode("ascii")

def _post_json(
    path: str,
    payload: dict,
    idempotency_key: str | None = None,
) -> dict:
    url = f"{RAZORPAY_API_BASE}{path}"
    data = json.dumps(payload).encode("utf-8")

    headers = {
        "Authorization": _basic_auth_header(),
        "Content-Type": "application/json",
        "Accept": "application/json",
    }

    if idempotency_key:
        headers["X-Payout-Idempotency"] = idempotency_key

    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers=headers,
    )

    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        try:
            err_msg = json.loads(body).get("error", {}).get("description") or body
        except Exception:
            err_msg = body or str(exc)
        raise RazorpayXError(f"RazorpayX HTTP {exc.code}: {err_msg}") from exc
    except Exception as exc:
        raise RazorpayXError(f"RazorpayX request failed: {exc}") from exc

def ensure_fund_account(pm) -> str:
    """Create a RazorpayX Contact + Fund Account once and cache its ID in pm.provider_ref."""
    if pm.provider == "razorpayx" and pm.provider_ref:
        return pm.provider_ref

    contact = _post_json("/contacts", {
        "name": pm.account_holder_name or pm.student.name,
        "email": pm.student.email or "",
        "contact": pm.student.mobile or "",
        "type": "vendor",
        "reference_id": f"thanal_stu_{pm.student_id}",
    })
    contact_id = contact["id"]

    if pm.method_type == "bank":
        # Decrypt bank account number strictly in memory for this API call
        acct_plain = get_fernet().decrypt(pm.account_number_encrypted.encode("ascii")).decode("utf-8")
        fa_payload = {
            "contact_id": contact_id,
            "account_type": "bank_account",
            "bank_account": {
                "name": pm.account_holder_name,
                "ifsc": pm.ifsc_code,
                "account_number": acct_plain,
            },
        }
    else:
        fa_payload = {
            "contact_id": contact_id,
            "account_type": "vpa",
            "vpa": {"address": pm.upi_id},
        }

    fa = _post_json("/fund_accounts", fa_payload)
    pm.provider = "razorpayx"
    pm.provider_ref = fa["id"]
    pm.save(update_fields=["provider", "provider_ref", "updated_at"])
    return pm.provider_ref


def send_payout(pm, amount_inr: int, reference_id: str, narration: str) -> dict:
    """Initiate a RazorpayX payout with an idempotency key."""
    fund_account_id = ensure_fund_account(pm)

    return _post_json(
        "/payouts",
        {
            "account_number": settings.RAZORPAYX_ACCOUNT_NUMBER,
            "fund_account_id": fund_account_id,
            "amount": int(amount_inr) * 100,
            "currency": "INR",
            "mode": "UPI" if pm.method_type == "upi" else "IMPS",
            "purpose": "payout",
            "queue_if_low_balance": True,
            "reference_id": reference_id[:40],
            "narration": narration[:30],
        },
        idempotency_key=str(uuid.uuid5(uuid.NAMESPACE_URL, reference_id)),
    )


def verify_webhook_signature(raw_body: bytes, signature: str) -> bool:
    """Verify RazorpayX X-Razorpay-Signature using HMAC-SHA256."""
    secret = settings.RAZORPAYX_WEBHOOK_SECRET
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())
