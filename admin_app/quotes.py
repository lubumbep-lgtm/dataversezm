"""Quotations (admins only): line items, validity date, status, printable view,
and one-click conversion of an accepted quote into an invoice."""

from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func

from .invoices import COMPANY, item_rows, next_number, parse_items
from .models import Client, Invoice, InvoiceItem, Quote, QuoteItem, db
from .utils import admin_required, parse_date, parse_int

bp = Blueprint("quotes", __name__, url_prefix="/finances/quotes")


@bp.route("/")
@login_required
@admin_required
def index():
    status = request.args.get("status", "open")
    quotes = Quote.query.order_by(Quote.issue_date.desc(), Quote.id.desc()).all()
    if status == "open":
        quotes = [q for q in quotes if q.display_status in ("draft", "sent")]
    elif status in ("draft", "sent", "accepted", "declined", "expired"):
        quotes = [q for q in quotes if q.display_status == status]
    awaiting = [q for q in Quote.query.all() if q.display_status == "sent"]
    return render_template(
        "quotes.html", quotes=quotes, status=status,
        awaiting_total=sum(q.total_cents for q in awaiting) / 100, awaiting_count=len(awaiting),
    )


def _form(quote, clients, client_id=None):
    return render_template(
        "quote_form.html", quote=quote, clients=clients, rows=item_rows(quote.items if quote else []),
        client_id=client_id or (quote.client_id if quote else None),
        default_valid=(date.today() + timedelta(days=30)).isoformat(), today=date.today(),
    )


def _save(quote: Quote) -> bool:
    client = db.session.get(Client, parse_int(request.form.get("client_id")) or 0)
    items, errors = parse_items(QuoteItem)
    if not client:
        errors.insert(0, "Pick a client.")
    if not items and not errors:
        errors.append("Add at least one line.")
    if errors:
        for e in errors:
            flash(e, "error")
        return False
    quote.client_id = client.id
    quote.issue_date = parse_date(request.form.get("issue_date")) or date.today()
    quote.valid_until = parse_date(request.form.get("valid_until"))
    quote.notes = request.form.get("notes", "").strip()
    quote.items.clear()
    db.session.flush()
    quote.items.extend(items)
    return True


@bp.route("/new", methods=["GET", "POST"])
@login_required
@admin_required
def create():
    clients = Client.query.order_by(func.lower(Client.name)).all()
    if request.method == "POST":
        quote = Quote(number=next_number(Quote, "QUO"), created_by_id=current_user.id, status="draft")
        db.session.add(quote)
        if _save(quote):
            db.session.commit()
            flash(f"Quotation {quote.number} created as a draft.", "ok")
            return redirect(url_for("quotes.detail", quote_id=quote.id))
        db.session.rollback()
    if not clients:
        flash("Add a client first, then create their quotation.", "error")
        return redirect(url_for("clients.index"))
    return _form(None, clients, parse_int(request.args.get("client")))


@bp.route("/<int:quote_id>")
@login_required
@admin_required
def detail(quote_id):
    quote = db.session.get(Quote, quote_id) or abort(404)
    return render_template("quote_detail.html", quote=quote, doc=quote, kind="quote", company=COMPANY)


@bp.route("/<int:quote_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def edit(quote_id):
    quote = db.session.get(Quote, quote_id) or abort(404)
    if quote.invoice_id:
        flash("This quotation was turned into an invoice, so it can't be edited.", "error")
        return redirect(url_for("quotes.detail", quote_id=quote.id))
    clients = Client.query.order_by(func.lower(Client.name)).all()
    if request.method == "POST":
        if _save(quote):
            db.session.commit()
            flash("Quotation saved.", "ok")
            return redirect(url_for("quotes.detail", quote_id=quote.id))
        db.session.rollback()
        quote = db.session.get(Quote, quote_id)
    return _form(quote, clients)


@bp.route("/<int:quote_id>/print")
@login_required
@admin_required
def printable(quote_id):
    quote = db.session.get(Quote, quote_id) or abort(404)
    return render_template("doc_print.html", doc=quote, kind="quote", company=COMPANY,
                           back=url_for("quotes.detail", quote_id=quote.id))


@bp.route("/<int:quote_id>/status", methods=["POST"])
@login_required
@admin_required
def set_status(quote_id):
    quote = db.session.get(Quote, quote_id) or abort(404)
    new = request.form.get("status")
    if new not in Quote.STATUSES:
        abort(400)
    if quote.invoice_id and new != "accepted":
        flash("This quotation is already an invoice.", "error")
    else:
        quote.status = new
        db.session.commit()
        flash(f"{quote.number} marked {new}.", "ok")
    return redirect(url_for("quotes.detail", quote_id=quote.id))


@bp.route("/<int:quote_id>/convert", methods=["POST"])
@login_required
@admin_required
def convert(quote_id):
    quote = db.session.get(Quote, quote_id) or abort(404)
    if quote.invoice_id:
        return redirect(url_for("invoices.detail", inv_id=quote.invoice_id))
    if quote.status != "accepted":
        flash("Mark the quotation as accepted first.", "error")
        return redirect(url_for("quotes.detail", quote_id=quote.id))
    notes = f"Based on quotation {quote.number}." + (f"\n{quote.notes}" if quote.notes else "")
    inv = Invoice(
        number=next_number(), client_id=quote.client_id, issue_date=date.today(),
        due_date=date.today() + timedelta(days=14), status="draft", notes=notes, created_by_id=current_user.id,
        items=[InvoiceItem(position=i.position, description=i.description, quantity=i.quantity,
                           unit_price_cents=i.unit_price_cents) for i in quote.items],
    )
    db.session.add(inv)
    db.session.flush()
    quote.invoice_id = inv.id
    db.session.commit()
    flash(f"Invoice {inv.number} created from {quote.number} as a draft. Check it, then mark it as sent.", "ok")
    return redirect(url_for("invoices.detail", inv_id=inv.id))


@bp.route("/<int:quote_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete(quote_id):
    quote = db.session.get(Quote, quote_id) or abort(404)
    if quote.status != "draft":
        flash("Only drafts can be deleted. Mark a sent quotation as declined instead.", "error")
        return redirect(url_for("quotes.detail", quote_id=quote.id))
    db.session.delete(quote)
    db.session.commit()
    flash("Draft deleted.", "ok")
    return redirect(url_for("quotes.index"))
