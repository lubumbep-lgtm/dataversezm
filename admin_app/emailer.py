"""Send email to clients through Resend (https://resend.com)."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

RESEND_URL = "https://api.resend.com/emails"


def is_configured() -> bool:
    return bool(os.environ.get("RESEND_API_KEY") and os.environ.get("RESEND_FROM"))


def send_email(to: str, subject: str, text: str, reply_to: str | None = None) -> str:
    """Send a plain-text email. Returns Resend's message id; raises RuntimeError on failure."""
    if not is_configured():
        raise RuntimeError("Email isn't set up yet: add RESEND_API_KEY and RESEND_FROM in Vercel.")
    payload = {"from": os.environ["RESEND_FROM"], "to": [to], "subject": subject, "text": text}
    reply = reply_to or os.environ.get("RESEND_REPLY_TO")
    if reply:
        payload["reply_to"] = reply
    req = urllib.request.Request(
        RESEND_URL,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {os.environ['RESEND_API_KEY']}",
            "Content-Type": "application/json",
            "User-Agent": "dataversezm-admin",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read() or b"{}").get("id", "")
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read()).get("message", "")
        except Exception:  # noqa: BLE001
            detail = ""
        raise RuntimeError(f"Resend refused the email ({e.code}){': ' + detail if detail else ''}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Couldn't reach Resend: {e.reason}") from e
