from __future__ import annotations

from datetime import date, datetime, timezone

from flask_login import LoginManager, UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


PRODUCTS = {"zogulitsa": "Zogulitsa", "antchito": "Antchito", "nkuku": "Nkuku"}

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
    product = db.Column(db.String(30))  # key in PRODUCTS, or None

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
    SERVICES = ["data science consulting", "analytics", "training", "product enquiry", "other"]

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
    product = db.Column(db.String(30))  # key in PRODUCTS for product enquiries
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"))

    assignee = db.relationship("User")
    client = db.relationship("Client", back_populates="requests")
    emails = db.relationship("EmailMessage", order_by="EmailMessage.sent_at", back_populates="request")

    @property
    def product_name(self):
        return PRODUCTS.get(self.product or "")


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


class ProductNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    product = db.Column(db.String(30), nullable=False)
    body = db.Column(db.Text, nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    author = db.relationship("User")


class EmailMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("website_request.id"))
    to = db.Column(db.String(255), nullable=False)
    subject = db.Column(db.String(255), nullable=False)
    body = db.Column(db.Text, nullable=False)
    status = db.Column(db.String(20), nullable=False)  # sent / failed
    error = db.Column(db.Text, default="")
    provider_id = db.Column(db.String(100), default="")
    sent_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    sent_at = db.Column(db.DateTime, default=utcnow)

    sent_by = db.relationship("User")
    request = db.relationship("WebsiteRequest", back_populates="emails")


SOON_DAYS = 30


class Client(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    company = db.Column(db.String(200), default="")
    email = db.Column(db.String(255), default="")
    phone = db.Column(db.String(50), default="")
    address = db.Column(db.Text, default="")
    notes = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=utcnow)

    subscriptions = db.relationship(
        "Subscription", back_populates="client", cascade="all, delete-orphan", order_by="Subscription.end_date"
    )
    invoices = db.relationship("Invoice", back_populates="client", order_by="Invoice.issue_date.desc()")
    quotes = db.relationship("Quote", back_populates="client", order_by="Quote.issue_date.desc()")
    requests = db.relationship("WebsiteRequest", back_populates="client", order_by="WebsiteRequest.received_at.desc()")

    @property
    def display_name(self) -> str:
        return f"{self.name} ({self.company})" if self.company and self.company != self.name else self.name

    @property
    def active_subscriptions(self):
        return [s for s in self.subscriptions if s.state != "ended"]

    @property
    def next_ending(self):
        live = [s for s in self.subscriptions if s.end_date and s.state != "ended"]
        return min(live, key=lambda s: s.end_date) if live else None


class Subscription(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    service = db.Column(db.String(60), nullable=False)  # a PRODUCTS key, or a service name
    plan = db.Column(db.String(120), default="")
    amount_cents = db.Column(db.Integer)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)

    client = db.relationship("Client", back_populates="subscriptions")

    @property
    def service_name(self) -> str:
        return PRODUCTS.get(self.service, self.service)

    @property
    def days_left(self):
        return (self.end_date - date.today()).days if self.end_date else None

    @property
    def state(self) -> str:
        d = self.days_left
        if d is None:
            return "active"
        if d < 0:
            return "ended"
        return "ending" if d <= SOON_DAYS else "active"


class Invoice(db.Model):
    STATUSES = ["draft", "sent", "paid", "cancelled"]

    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(30), unique=True, nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    issue_date = db.Column(db.Date, nullable=False, default=date.today)
    due_date = db.Column(db.Date)
    status = db.Column(db.String(20), nullable=False, default="draft")
    notes = db.Column(db.Text, default="")
    paid_on = db.Column(db.Date)  # date the balance reached zero
    transaction_id = db.Column(db.Integer, db.ForeignKey("transaction.id"))  # legacy: single full payment
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    client = db.relationship("Client", back_populates="invoices")
    items = db.relationship("InvoiceItem", cascade="all, delete-orphan", order_by="InvoiceItem.position")
    payments = db.relationship(
        "Payment", back_populates="invoice", cascade="all, delete-orphan", order_by="Payment.paid_on"
    )

    @property
    def total_cents(self) -> int:
        return sum(i.total_cents for i in self.items)

    @property
    def total(self) -> float:
        return self.total_cents / 100

    @property
    def paid_cents(self) -> int:
        return sum(p.amount_cents for p in self.payments)

    @property
    def balance_cents(self) -> int:
        return max(self.total_cents - self.paid_cents, 0)

    @property
    def balance(self) -> float:
        return self.balance_cents / 100

    @property
    def display_status(self) -> str:
        if self.status == "sent":
            if self.due_date and self.due_date < date.today():
                return "overdue"
            if self.paid_cents:
                return "partially paid"
        return self.status

    def refresh_paid_status(self) -> None:
        """Paid once payments cover the total; back to sent if a payment is removed."""
        if self.total_cents and self.paid_cents >= self.total_cents:
            self.status = "paid"
            self.paid_on = max(p.paid_on for p in self.payments)
        elif self.status == "paid":
            self.status = "sent"
            self.paid_on = None


class InvoiceItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoice.id"), nullable=False)
    position = db.Column(db.Integer, default=0)
    description = db.Column(db.String(255), nullable=False)
    quantity = db.Column(db.Numeric(10, 2), nullable=False, default=1)
    unit_price_cents = db.Column(db.Integer, nullable=False)

    @property
    def total_cents(self) -> int:
        return int(round(float(self.quantity) * self.unit_price_cents))


class Payment(db.Model):
    METHODS = ["bank transfer", "mobile money", "cash", "card", "cheque", "other"]

    id = db.Column(db.Integer, primary_key=True)
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoice.id"), nullable=False)
    amount_cents = db.Column(db.Integer, nullable=False)
    paid_on = db.Column(db.Date, nullable=False, default=date.today)
    method = db.Column(db.String(30), default="")
    reference = db.Column(db.String(120), default="")
    transaction_id = db.Column(db.Integer, db.ForeignKey("transaction.id"))
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    invoice = db.relationship("Invoice", back_populates="payments")

    @property
    def amount(self) -> float:
        return self.amount_cents / 100


class Quote(db.Model):
    STATUSES = ["draft", "sent", "accepted", "declined"]

    id = db.Column(db.Integer, primary_key=True)
    number = db.Column(db.String(30), unique=True, nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    issue_date = db.Column(db.Date, nullable=False, default=date.today)
    valid_until = db.Column(db.Date)
    status = db.Column(db.String(20), nullable=False, default="draft")
    notes = db.Column(db.Text, default="")
    invoice_id = db.Column(db.Integer, db.ForeignKey("invoice.id"))
    created_by_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

    client = db.relationship("Client", back_populates="quotes")
    items = db.relationship("QuoteItem", cascade="all, delete-orphan", order_by="QuoteItem.position")
    invoice = db.relationship("Invoice")

    @property
    def total_cents(self) -> int:
        return sum(i.total_cents for i in self.items)

    @property
    def total(self) -> float:
        return self.total_cents / 100

    @property
    def display_status(self) -> str:
        if self.status == "sent" and self.valid_until and self.valid_until < date.today():
            return "expired"
        return self.status


class QuoteItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    quote_id = db.Column(db.Integer, db.ForeignKey("quote.id"), nullable=False)
    position = db.Column(db.Integer, default=0)
    description = db.Column(db.String(255), nullable=False)
    quantity = db.Column(db.Numeric(10, 2), nullable=False, default=1)
    unit_price_cents = db.Column(db.Integer, nullable=False)

    @property
    def total_cents(self) -> int:
        return int(round(float(self.quantity) * self.unit_price_cents))
