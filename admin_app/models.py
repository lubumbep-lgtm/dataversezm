from __future__ import annotations

from datetime import date, datetime, timezone

from flask_login import LoginManager, UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


db = SQLAlchemy()
login_manager = LoginManager()
login_manager.login_view = "auth.login"


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(255), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    @property
    def is_active(self) -> bool:  # Flask-Login uses this to block disabled accounts
        return self.active


@login_manager.user_loader
def load_user(user_id: str):
    return db.session.get(User, int(user_id))


class Task(db.Model):
    STATUSES = ["todo", "in_progress", "done"]
    PRIORITIES = ["low", "normal", "high"]

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    notes = db.Column(db.Text, default="")
    due_date = db.Column(db.Date)
    status = db.Column(db.String(20), default="todo", nullable=False)
    priority = db.Column(db.String(10), default="normal", nullable=False)
    assignee_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    assignee = db.relationship("User", foreign_keys=[assignee_id])
    created_by = db.relationship("User", foreign_keys=[created_by_id])

    @property
    def overdue(self) -> bool:
        return bool(self.due_date and self.due_date < date.today() and self.status != "done")


class Appointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    start = db.Column(db.DateTime, nullable=False)
    end = db.Column(db.DateTime)
    location = db.Column(db.String(200), default="")
    notes = db.Column(db.Text, default="")
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

    owner = db.relationship("User", foreign_keys=[owner_id])


class WebsiteRequest(db.Model):
    STATUSES = ["new", "contacted", "proposal", "won", "lost"]
    SERVICES = ["data science consulting", "analytics", "training", "other"]

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    email = db.Column(db.String(255), nullable=False)
    company = db.Column(db.String(200), default="")
    phone = db.Column(db.String(50), default="")
    service = db.Column(db.String(60), default="data science consulting")
    message = db.Column(db.Text, default="")
    status = db.Column(db.String(20), default="new", nullable=False)
    assignee_id = db.Column(db.Integer, db.ForeignKey("user.id"))
    received_at = db.Column(db.DateTime, default=utcnow)

    assignee = db.relationship("User")


class Transaction(db.Model):
    KINDS = ["income", "expense"]

    id = db.Column(db.Integer, primary_key=True)
    kind = db.Column(db.String(10), nullable=False)
    amount_cents = db.Column(db.Integer, nullable=False)
    category = db.Column(db.String(80), default="")
    description = db.Column(db.String(255), default="")
    date = db.Column(db.Date, nullable=False, default=date.today)
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)

    @property
    def amount(self) -> float:
        return self.amount_cents / 100
