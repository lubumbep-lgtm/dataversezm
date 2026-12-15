"""Invoices (admins only): line items, status, printable view; paying one records income."""

from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from .models import Client, Invoice, InvoiceItem, Transaction, db
from .utils import admin_required, parse_cents, parse_date, parse_int

bp = Blueprint("invoices", __name__, url_prefix="/finances/invoices")

COMPANY = {
    "name": "DataVerse Analytics Zambia Limited",
    "reg": "Reg. No. 120261057704",
    "email": "dataversezm@gmail.com",
    "phone": "+260 970 388 501",
    "web": "dataversezm.com",
}
BLANK_ROWS = 3


def _next_number() -> str:
    year = date.today().year
    prefix = f"INV-{year}-"
    last = (
        db.session.query(Invoice.number).filter(Invoice.number.like(prefix + "%")).order_by(Invoice.number.desc()).first()
    )
    n = int(last[0].rsplit("-", 1)[1]) + 1 if last else 1
    return f"{prefix}{n:04d}"


@bp.route("/")
@login_required
@admin_required
def index():
    status = request.args.get("status", "open")
    invoices = Invoice.query.order_by(Invoice.issue_date.desc(), Invoice.id.desc()).all()
    if status == "open":
        invoices = [i for i in invoices if i.status in ("draft", "sent")]
    elif status in ("draft", "sent", "paid", "cancelled", "overdue"):
        invoices = [i for i in invoices if i.display_status == status]
    all_inv = Invoice.query.all()
    outstanding = sum(i.total_cents for i in all_inv if i.status == "sent") / 100
    overdue = [i for i in all_inv if i.display_status == "overdue"]
    return render_template(
        "invoices.html", invoices=invoices, status=status, outstanding=outstanding,
        overdue_total=sum(i.total_cents for i in overdue) / 100, overdue_count=len(overdue),
    )


def _parse_items():
    items, errors = [], []
    descs = request.form.getlist("item_description")
    qtys = request.form.getlist("item_quantity")
    prices = request.form.getlist("item_price")
    for pos, (d, q, p) in enumerate(zip(descs, qtys, prices)):
        d = d.strip()
        if not d and not p.strip():
            continue
        try:
            qty = Decimal((q or "1").strip())
        except InvalidOperation:
            qty = Decimal(-1)
        cents = parse_cents(p)
        if not d or cents is None or qty <= 0:
            errors.append(f"Line {pos + 1} needs a description, a quantity above 0 and a price.")
            continue
        items.append(InvoiceItem(position=pos, description=d[:255], quantity=qty, unit_price_cents=cents))
    return items, errors


def _form(inv: Invoice | None, clients, client_id=None):
    rows = [
        {"description": i.description, "quantity": f"{i.quantity.normalize():f}", "price": f"{i.unit_price_cents / 100:.2f}"}
        for i in (inv.items if inv else [])
    ] + [{"description": "", "quantity": "1", "price": ""} for _ in range(BLANK_ROWS)]
    return render_template(
        "invoice_form.html", inv=inv, clients=clients, rows=rows,
        client_id=client_id or (inv.client_id if inv else None),
        default_due=(date.today() + timedelta(days=14)).isoformat(), today=date.today(),
    )


def _save(inv: Invoice) -> bool:
    client = db.session.get(Client, parse_int(request.form.get("client_id")) or 0)
    items, errors = _parse_items()
    if not client:
        errors.insert(0, "Pick a client.")
    if not items and not errors:
        errors.append("Add at least one line.")
    if errors:
        for e in errors:
            flash(e, "error")
        return False
    inv.client_id = client.id
    inv.issue_date = parse_date(request.form.get("issue_date")) or date.today()
    inv.due_date = parse_date(request.form.get("due_date"))
    inv.notes = request.form.get("notes", "").strip()
    inv.items.clear()
    db.session.flush()
    inv.items.extend(items)
    return True


@bp.route("/new", methods=["GET", "POST"])
@login_required
@admin_required
def create():
    clients = Client.query.order_by(func.lower(Client.name)).all()
    if request.method == "POST":
        inv = Invoice(number=_next_number(), created_by_id=current_user.id, status="draft")
        db.session.add(inv)
        if _save(inv):
            db.session.commit()
            flash(f"Invoice {inv.number} created as a draft.", "ok")
            return redirect(url_for("invoices.detail", inv_id=inv.id))
        db.session.rollback()
    if not clients:
        flash("Add a client first, then create their invoice.", "error")
        return redirect(url_for("clients.index"))
    return _form(None, clients, parse_int(request.args.get("client")))


@bp.route("/<int:inv_id>", methods=["GET"])
@login_required
@admin_required
def detail(inv_id):
    inv = db.session.get(Invoice, inv_id) or abort(404)
    return render_template("invoice_detail.html", inv=inv, company=COMPANY, statuses=Invoice.STATUSES, today=date.today())


@bp.route("/<int:inv_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def edit(inv_id):
    inv = db.session.get(Invoice, inv_id) or abort(404)
    if inv.status == "paid":
        flash("Paid invoices can't be edited.", "error")
        return redirect(url_for("invoices.detail", inv_id=inv.id))
    clients = Client.query.order_by(func.lower(Client.name)).all()
    if request.method == "POST":
        if _save(inv):
            db.session.commit()
            flash("Invoice saved.", "ok")
            return redirect(url_for("invoices.detail", inv_id=inv.id))
        db.session.rollback()
        inv = db.session.get(Invoice, inv_id)
    return _form(inv, clients)


@bp.route("/<int:inv_id>/print")
@login_required
@admin_required
def printable(inv_id):
    inv = db.session.get(Invoice, inv_id) or abort(404)
    return render_template("invoice_print.html", inv=inv, company=COMPANY)


@bp.route("/<int:inv_id>/status", methods=["POST"])
@login_required
@admin_required
def set_status(inv_id):
    inv = db.session.get(Invoice, inv_id) or abort(404)
    new = request.form.get("status")
    if new not in Invoice.STATUSES:
        abort(400)
    if new == "paid" and inv.status != "paid":
        inv.paid_on = parse_date(request.form.get("paid_on")) or date.today()
        t = Transaction(
            kind="income", amount_cents=inv.total_cents, category="Invoices",
            description=f"{inv.number} · {inv.client.display_name}"[:255], date=inv.paid_on,
            created_by_id=current_user.id,
        )
        db.session.add(t)
        db.session.flush()
        inv.transaction_id = t.id
        flash(f"{inv.number} marked paid and added to income.", "ok")
    elif new != "paid" and inv.status == "paid":
        if inv.transaction_id:
            t = db.session.get(Transaction, inv.transaction_id)
            if t:
                db.session.delete(t)
        inv.paid_on, inv.transaction_id = None, None
        flash(f"{inv.number} is no longer paid; its income entry was removed.", "ok")
    else:
        flash(f"{inv.number} marked {new}.", "ok")
    inv.status = new
    db.session.commit()
    return redirect(url_for("invoices.detail", inv_id=inv.id))


@bp.route("/<int:inv_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete(inv_id):
    inv = db.session.get(Invoice, inv_id) or abort(404)
    if inv.status != "draft":
        flash("Only drafts can be deleted. Cancel a sent invoice instead.", "error")
        return redirect(url_for("invoices.detail", inv_id=inv.id))
    db.session.delete(inv)
    db.session.commit()
    flash("Draft deleted.", "ok")
    return redirect(url_for("invoices.index"))
