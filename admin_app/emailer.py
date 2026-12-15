"""Send email to clients through Resend (https://resend.com)."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

RESEND_URL = "https://api.resend.com/emails"
DEFAULT_FROM = "DataVerseZM <hello@dataversezm.com>"
_EMAIL = r"[^@\s<>\"']+@[^@\s<>\"']+\.[A-Za-z]{2,}"


def _clean(value: str) -> str:
    """Trim spaces and any quotes pasted around the value (e.g. "..." or '...')."""
    value = (value or "").strip()
    while len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'`":
        value = value[1:-1].strip()
    return value


def sender() -> str:
    """RESEND_FROM as Resend expects it: `email@domain` or `Name <email@domain>`.

    Forgives stray quotes and spaces, a bare name (uses the default address),
    and a bare address. Anything unusable falls back to DEFAULT_FROM.
    """
    raw = _clean(os.environ.get("RESEND_FROM", ""))
    if not raw:
        return DEFAULT_FROM
    if re.fullmatch(_EMAIL, raw):
        return raw
    m = re.fullmatch(r"(.*?)\s*<\s*(" + _EMAIL + r")\s*>", raw)
    if m:
        name = _clean(m.group(1)).replace('"', "").replace("<", "").replace(">", "")
        return f"{name} <{m.group(2)}>" if name else m.group(2)
    m = re.search(_EMAIL, raw)
    if m:  # e.g. "DataVerseZM hello@dataversezm.com" without the angle brackets
        name = _clean(raw.replace(m.group(0), "")).strip(" <>,")
        return f"{name} <{m.group(0)}>" if name else m.group(0)
    if "@" not in raw and "<" not in raw and len(raw) <= 60:  # just a display name
        return f"{raw} <{DEFAULT_FROM.split('<')[1]}"
    return DEFAULT_FROM


def is_configured() -> bool:
    return bool(_clean(os.environ.get("RESEND_API_KEY", "")))


def send_email(to: str, subject: str, text: str, reply_to: str | None = None) -> str:
    """Send a plain-text email. Returns Resend's message id; raises RuntimeError on failure."""
    if not is_configured():
        raise RuntimeError("Email isn't set up yet: add RESEND_API_KEY in Vercel.")
    from_ = sender()
    payload = {"from": from_, "to": [to], "subject": subject, "text": text}
    reply = reply_to or os.environ.get("RESEND_REPLY_TO")
    if reply:
        payload["reply_to"] = reply
    req = urllib.request.Request(
        RESEND_URL,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {_clean(os.environ['RESEND_API_KEY'])}",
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
        hint = ""
        if e.code == 422 and "from" in detail.lower():
            hint = f" Sent from {from_!r}. Check RESEND_FROM in Vercel, e.g. {DEFAULT_FROM}."
        elif e.code == 403 and "domain" in detail.lower():
            hint = f" Sent from {from_!r}. That address's domain must be verified under Domains in Resend."
        elif e.code in (401, 403) and "key" in detail.lower():
            hint = " Check RESEND_API_KEY in Vercel."
        raise RuntimeError(f"Resend refused the email ({e.code}){': ' + detail if detail else ''}{hint}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Couldn't reach Resend: {e.reason}") from e
