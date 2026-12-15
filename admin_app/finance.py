from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import extract, func

from .models import Transaction, db
from .utils import admin_required, parse_cents, parse_date, parse_int

bp = Blueprint("finance", __name__, url_prefix="/finances")


@bp.route("/")
@login_required
@admin_required
def index():
    today = date.today()
    year = parse_int(request.args.get("year")) or today.year
    rows = (
        Transaction.query.filter(extract("year", Transaction.date) == year)
        .order_by(Transaction.date.desc(), Transaction.id.desc())
        .all()
    )
    months = []
    for m in range(1, 13):
        inc = sum(t.amount_cents for t in rows if t.date.month == m and t.kind == "income")
        exp = sum(t.amount_cents for t in rows if t.date.month == m and t.kind == "expense")
        months.append({"month": date(year, m, 1).strftime("%b"), "income": inc / 100, "expense": exp / 100})
    totals = {
        "income": sum(m["income"] for m in months),
        "expense": sum(m["expense"] for m in months),
    }
    totals["net"] = totals["income"] - totals["expense"]
    categories = (
        db.session.query(Transaction.category, func.sum(Transaction.amount_cents))
        .filter(extract("year", Transaction.date) == year, Transaction.kind == "expense")
        .group_by(Transaction.category)
        .order_by(func.sum(Transaction.amount_cents).desc())
        .all()
    )
    peak = max([max(m["income"], m["expense"]) for m in months] + [1])
    return render_template(
        "finances.html", rows=rows, months=months, totals=totals, year=year,
        categories=[(c or "Uncategorized", s / 100) for c, s in categories], peak=peak, today=today,
    )


@bp.route("/new", methods=["POST"])
@login_required
@admin_required
def create():
    kind = request.form.get("kind")
    cents = parse_cents(request.form.get("amount"))
    if kind not in Transaction.KINDS or cents is None:
        flash("Pick income or expense and enter an amount above zero.", "error")
        return redirect(url_for("finance.index"))
    t = Transaction(
        kind=kind,
        amount_cents=cents,
        category=request.form.get("category", "").strip()[:80],
        description=request.form.get("description", "").strip()[:255],
        date=parse_date(request.form.get("date")) or date.today(),
        created_by_id=current_user.id,
    )
    db.session.add(t)
    db.session.commit()
    flash("Entry added.", "ok")
    return redirect(url_for("finance.index", year=t.date.year))


@bp.route("/<int:tx_id>/delete", methods=["POST"])
@login_required
@admin_required
def delete(tx_id):
    t = db.session.get(Transaction, tx_id) or abort(404)
    db.session.delete(t)
    db.session.commit()
    flash("Entry deleted.", "ok")
    return redirect(url_for("finance.index", year=t.date.year))
