"""DataVerseZM admin: the team's internal workspace, served under /admin on the website.

Sections: today, tasks, calendar, website requests, finances (admins), team logins.
"""

from __future__ import annotations

import os
import secrets

import click
from flask import Flask, abort, request, session

from .models import User, db, login_manager

PREFIX = "/admin"


DB_VARS = ("DATABASE_URL", "POSTGRES_URL", "DATABASE_URL_UNPOOLED", "POSTGRES_URL_NON_POOLING")


def find_database_url() -> str:
    """Postgres URL from the usual names, including ones with a custom prefix
    (Vercel's Neon integration lets you set one, e.g. NEON_DATABASE_URL)."""
    for name in DB_VARS:
        if os.environ.get(name):
            return os.environ[name]
    for name, value in sorted(os.environ.items()):
        if value and name.endswith(DB_VARS) and value.startswith(("postgres://", "postgresql://")):
            return value
    return ""


def _database_url(instance_path: str) -> str:
    url = find_database_url()
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url or f"sqlite:///{os.path.join(instance_path, 'admin.db')}"


def create_app(config: dict | None = None) -> Flask:
    try:
        from dotenv import load_dotenv

        load_dotenv()
    except ImportError:  # python-dotenv is only needed for local development
        pass

    on_vercel = bool(os.environ.get("VERCEL"))
    instance_path = "/tmp/admin-instance" if on_vercel else None
    app = Flask(
        __name__,
        static_url_path=f"{PREFIX}/static",
        instance_path=instance_path,
        instance_relative_config=True,
    )
    os.makedirs(app.instance_path, exist_ok=True)

    secret = os.environ.get("SECRET_KEY")
    if on_vercel and not (config or {}).get("TESTING"):
        if not secret:
            raise RuntimeError("Set SECRET_KEY in the Vercel project's environment variables.")
        if not find_database_url():
            raise RuntimeError("Set DATABASE_URL (Postgres) in the Vercel project's environment variables.")

    app.config.update(
        SECRET_KEY=secret or "dev-only-change-me",
        SQLALCHEMY_DATABASE_URI=_database_url(app.instance_path),
        SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
        SESSION_COOKIE_NAME="dvz_admin",
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=on_vercel,
        REMEMBER_COOKIE_SECURE=on_vercel,
        REMEMBER_COOKIE_PATH=PREFIX,
    )
    if config:
        app.config.update(config)

    db.init_app(app)
    login_manager.init_app(app)

    from . import admin, auth, calendar, clients, demo, finance, inbox, invoices, products, quotes, tasks

    for module in (auth, tasks, calendar, inbox, clients, products, finance, invoices, quotes, admin):
        app.register_blueprint(module.bp, url_prefix=PREFIX + (module.bp.url_prefix or ""))
    app.register_blueprint(inbox.public_bp)  # /api/enquiry, used by the contact form

    @app.after_request
    def no_index(resp):
        if request.path.startswith(PREFIX):
            resp.headers["X-Robots-Tag"] = "noindex, nofollow"
            resp.headers["Cache-Control"] = "no-store"
        return resp

    _setup_csrf(app)
    _register_commands(app)
    demo.register(app)

    @app.context_processor
    def nav_products():
        from .models import PRODUCTS

        return {"PRODUCTS": PRODUCTS, "CURRENCY": os.environ.get("CURRENCY", "ZMW")}

    with app.app_context():
        db.create_all()
        _add_missing_columns()
        _backfill_payments()
        _bootstrap_admin()

    return app


# Columns added after the first release. create_all() makes new tables but never
# changes existing ones, so add these by hand when an older database lacks them.
NEW_COLUMNS = {
    "task": {"product": "VARCHAR(30)"},
    "website_request": {"product": "VARCHAR(30)", "client_id": "INTEGER REFERENCES client(id)"},
}


def _add_missing_columns() -> None:
    from sqlalchemy import inspect, text

    inspector = inspect(db.engine)
    for table, columns in NEW_COLUMNS.items():
        existing = {c["name"] for c in inspector.get_columns(table)}
        for name, sql_type in columns.items():
            if name not in existing:
                with db.engine.begin() as conn:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {sql_type}"))


def _backfill_payments() -> None:
    """Invoices marked paid before partial payments existed: give each a Payment row
    for its full amount, reusing the income entry that was already recorded."""
    from .models import Invoice, Payment

    legacy = Invoice.query.filter(Invoice.status == "paid", ~Invoice.payments.any()).all()
    for inv in legacy:
        db.session.add(Payment(
            invoice_id=inv.id, amount_cents=inv.total_cents, paid_on=inv.paid_on or inv.issue_date,
            method="", reference="", transaction_id=inv.transaction_id, created_by_id=inv.created_by_id,
        ))
    if legacy:
        db.session.commit()


def _bootstrap_admin() -> None:
    """Make sure the account named by ADMIN_EMAIL / ADMIN_PASSWORD exists as an admin.

    It is only created if missing; an existing account's password is never overwritten.
    """
    email = (os.environ.get("ADMIN_EMAIL") or "").strip().lower()
    password = (os.environ.get("ADMIN_PASSWORD") or "").strip()
    if not email and not password:
        return
    if not email or "@" not in email or len(password) < 8:
        print("[admin] ADMIN_EMAIL must be an email and ADMIN_PASSWORD at least 8 characters; no admin created.")
        return
    if User.query.filter_by(email=email).first():
        return
    user = User(email=email, name=(os.environ.get("ADMIN_NAME") or email.split("@")[0]).strip().title(), is_admin=True)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    print(f"[admin] Created admin account for {email}.")


def _setup_csrf(app: Flask) -> None:
    """Minimal CSRF protection for every form POST made from inside the admin."""

    def csrf_token() -> str:
        if "_csrf" not in session:
            session["_csrf"] = secrets.token_urlsafe(32)
        return session["_csrf"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def check_csrf():
        if request.method != "POST":
            return
        if request.endpoint == "public.enquiry":  # public contact form, see inbox.py
            return
        sent = request.form.get("_csrf", "")
        if not sent or not secrets.compare_digest(sent, session.get("_csrf", "")):
            abort(400, "Form expired. Go back, refresh the page and try again.")


def _register_commands(app: Flask) -> None:
    @app.cli.command("create-admin")
    @click.option("--email", prompt=True)
    @click.option("--name", prompt=True)
    @click.password_option()
    def create_admin(email: str, name: str, password: str) -> None:
        """Create an admin account."""
        if User.query.filter_by(email=email.lower()).first():
            raise click.ClickException("A user with that email already exists.")
        user = User(email=email.lower(), name=name, is_admin=True)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        click.echo(f"Admin {email} created.")
