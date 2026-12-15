"""Client list: contact details, the services/products they use, and subscription end dates."""

from datetime import date, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import login_required
from sqlalchemy import func, or_

from .models import PRODUCTS, SOON_DAYS, Client, Subscription, WebsiteRequest, db
from .utils import parse_cents, parse_date

bp = Blueprint("clients", __name__, url_prefix="/clients")

SERVICES = ["Data science consulting", "Analytics", "Training"]


def ending_soon(days: int = SOON_DAYS):
    """Subscriptions that end between today and `days` from now, soonest first."""
    today = date.today()
    return (
        Subscription.query.filter(Subscription.end_date >= today, Subscription.end_date <= today + timedelta(days=days))
        .order_by(Subscription.end_date)
        .all()
    )


@bp.route("/")
@login_required
def index():
    q_text = request.args.get("q", "").strip()
    show = request.args.get("show", "all")
    q = Client.query
    if q_text:
        like = f"%{q_text}%"
        q = q.filter(or_(Client.name.ilike(like), Client.company.ilike(like), Client.email.ilike(like)))
    clients = q.order_by(func.lower(Client.name)).all()
    if show == "ending":
        clients = [c for c in clients if c.next_ending and c.next_ending.state == "ending"]
        clients.sort(key=lambda c: c.next_ending.end_date)
    elif show in PRODUCTS or show in SERVICES:
        clients = [c for c in clients if any(s.service == show and s.state != "ended" for s in c.subscriptions)]
    return render_template(
        "clients.html", clients=clients, q=q_text, show=show, services=SERVICES,
        soon_count=len({s.client_id for s in ending_soon()}),
    )


def _fill(c: Client) -> bool:
    name = request.form.get("name", "").strip()
    if not name:
        flash("A client needs a name.", "error")
        return False
    c.name = name[:200]
    for field, limit in (("company", 200), ("email", 255), ("phone", 50)):
        setattr(c, field, request.form.get(field, "").strip()[:limit])
    c.address = request.form.get("address", "").strip()
    c.notes = request.form.get("notes", "").strip()
    return True


@bp.route("/new", methods=["POST"])
@login_required
def create():
    c = Client()
    if not _fill(c):
        return redirect(url_for("clients.index"))
    db.session.add(c)
    db.session.commit()
    flash(f"{c.name} added.", "ok")
    return redirect(url_for("clients.detail", client_id=c.id))


@bp.route("/from-request/<int:req_id>", methods=["POST"])
@login_required
def from_request(req_id):
    r = db.session.get(WebsiteRequest, req_id) or abort(404)
    c = Client.query.filter(func.lower(Client.email) == r.email.lower()).first() if r.email else None
    if c is None:
        c = Client(name=r.name, company=r.company, email=r.email, phone=r.phone)
        db.session.add(c)
        flash(f"{r.name} added as a client.", "ok")
    else:
        flash(f"Linked to existing client {c.name}.", "ok")
    db.session.flush()
    r.client_id = c.id
    # Link their other requests from the same email too
    WebsiteRequest.query.filter(
        func.lower(WebsiteRequest.email) == r.email.lower(), WebsiteRequest.client_id.is_(None)
    ).update({"client_id": c.id}, synchronize_session=False)
    if r.product and not any(s.service == r.product for s in c.subscriptions):
        db.session.add(Subscription(client_id=c.id, service=r.product, start_date=date.today()))
    db.session.commit()
    return redirect(url_for("clients.detail", client_id=c.id))


@bp.route("/<int:client_id>", methods=["GET", "POST"])
@login_required
def detail(client_id):
    c = db.session.get(Client, client_id) or abort(404)
    if request.method == "POST":
        if _fill(c):
            db.session.commit()
            flash("Client saved.", "ok")
        return redirect(url_for("clients.detail", client_id=c.id))
    linked = {r.id for r in c.requests}
    by_email = (
        WebsiteRequest.query.filter(func.lower(WebsiteRequest.email) == c.email.lower()).all() if c.email else []
    )
    requests_ = list(c.requests) + [r for r in by_email if r.id not in linked]
    requests_.sort(key=lambda r: r.received_at, reverse=True)
    return render_template("client_detail.html", c=c, requests=requests_, services=SERVICES)


@bp.route("/<int:client_id>/subscriptions", methods=["POST"])
@login_required
def add_subscription(client_id):
    c = db.session.get(Client, client_id) or abort(404)
    service = request.form.get("service", "")
    if service not in PRODUCTS and service not in SERVICES:
        flash("Pick a product or service.", "error")
        return redirect(url_for("clients.detail", client_id=c.id))
    start, end = parse_date(request.form.get("start_date")), parse_date(request.form.get("end_date"))
    if start and end and end < start:
        flash("The end date is before the start date.", "error")
        return redirect(url_for("clients.detail", client_id=c.id))
    db.session.add(Subscription(
        client_id=c.id, service=service, plan=request.form.get("plan", "").strip()[:120],
        amount_cents=parse_cents(request.form.get("amount")), start_date=start, end_date=end,
    ))
    db.session.commit()
    flash("Subscription added.", "ok")
    return redirect(url_for("clients.detail", client_id=c.id))


@bp.route("/<int:client_id>/subscriptions/<int:sub_id>", methods=["POST"])
@login_required
def update_subscription(client_id, sub_id):
    s = db.session.get(Subscription, sub_id)
    if not s or s.client_id != client_id:
        abort(404)
    if request.form.get("action") == "delete":
        db.session.delete(s)
        flash("Subscription removed.", "ok")
    else:
        new_end = parse_date(request.form.get("end_date"))
        if new_end:
            s.end_date = new_end
            flash(f"{s.service_name} now ends {new_end.strftime('%b %d, %Y')}.", "ok")
    db.session.commit()
    return redirect(url_for("clients.detail", client_id=client_id))


@bp.route("/<int:client_id>/delete", methods=["POST"])
@login_required
def delete(client_id):
    c = db.session.get(Client, client_id) or abort(404)
    if c.invoices:
        flash("This client has invoices, so it can't be deleted.", "error")
        return redirect(url_for("clients.detail", client_id=c.id))
    WebsiteRequest.query.filter_by(client_id=c.id).update({"client_id": None})
    db.session.delete(c)
    db.session.commit()
    flash("Client deleted.", "ok")
    return redirect(url_for("clients.index"))
