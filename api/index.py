"""Vercel entry point: serves /admin/* and /api/enquiry with the Flask admin app."""

import html
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _setup_error_app(exc):
    """A tiny WSGI app that explains why the admin couldn't start, instead of a bare 500."""
    problem = f"{type(exc).__name__}: {exc}" if isinstance(exc, RuntimeError) else type(exc).__name__
    present = sorted(
        n for n in ("SECRET_KEY", "DATABASE_URL", "POSTGRES_URL", "ADMIN_EMAIL", "ADMIN_PASSWORD") if os.environ.get(n)
    )
    page = f"""<!doctype html><meta charset="utf-8"><meta name="robots" content="noindex">
<title>Admin setup needed</title>
<body style="font-family:system-ui;max-width:640px;margin:10vh auto;padding:0 20px;line-height:1.5">
<h1>The admin couldn't start</h1>
<p><b>Problem:</b> {html.escape(problem)}</p>
<p><b>Settings this deployment can see:</b> {html.escape(", ".join(present) or "none")}</p>
<p>Check the environment variables in the Vercel project (for both Production and Preview),
redeploy, and see the function logs for the full error.</p>
</body>""".encode()

    def error_app(environ, start_response):
        if environ.get("PATH_INFO") == "/api/enquiry":
            start_response("503 Service Unavailable", [("Content-Type", "application/json")])
            return [b'{"error": "The enquiry form is temporarily unavailable. Please email us."}']
        start_response("503 Service Unavailable", [("Content-Type", "text/html; charset=utf-8")])
        return [page]

    return error_app


def _load():
    try:
        from admin_app import create_app

        return create_app()
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()  # full details go to the Vercel function logs
        return _setup_error_app(exc)


app = _load()
