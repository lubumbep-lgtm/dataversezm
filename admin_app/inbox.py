"""Requests that come in through the website contact form (mainly data science consulting)."""

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from . import emailer
from .models import PRODUCTS, EmailMessage, User, WebsiteRequest, db
from .utils import parse_int

bp = Blueprint("inbox", __name__, url_prefix="/requests")


@bp.route("/")
@login_required
def index():
    status = request.args.get("status", "open")
    service = request.args.get("service", "")
    product = request.args.get("product", "")
    q = WebsiteRequest.query
    if product in PRODUCTS:
        q = q.filter_by(product=product)
    if status == "open":
        q = q.filter(WebsiteRequest.status.notin_(["won", "lost"]))
    elif status in WebsiteRequest.STATUSES:
        q = q.filter_by(status=status)
    if service:
        q = q.filter_by(service=service)
    items = q.order_by(WebsiteRequest.received_at.desc()).all()
    counts = {s: WebsiteRequest.query.filter_by(status=s).count() for s in WebsiteRequest.STATUSES}
    return render_template(
        "requests.html", items=items, status=status, service=service, product=product,
        counts=counts, WR=WebsiteRequest,
    )


@bp.route("/<int:req_id>", methods=["GET", "POST"])
@login_required
def detail(req_id):
    item = db.session.get(WebsiteRequest, req_id) or abort(404)
    if request.method == "POST":
        if request.form.get("status") in WebsiteRequest.STATUSES:
            item.status = request.form["status"]
        assignee = parse_int(request.form.get("assignee_id"))
        item.assignee_id = assignee if assignee and db.session.get(User, assignee) else None
        db.session.commit()
        flash("Request updated.", "ok")
        return redirect(url_for("inbox.detail", req_id=item.id))
    users = User.query.filter_by(active=True).order_by(User.name).all()
    first = item.name.split()[0] if item.name else ""
    default_subject = f"Re: your {item.product_name or 'DataVerseZM'} enquiry"
    default_body = f"Hi {first},\n\nThank you for getting in touch with DataVerseZM.\n\n\n\nBest regards,\n{current_user.name}\nDataVerseZM"
    return render_template(
        "request_detail.html", item=item, users=users, WR=WebsiteRequest,
        email_ready=emailer.is_configured(), email_from=emailer.sender(), default_subject=default_subject, default_body=default_body,
    )


@bp.route("/<int:req_id>/email", methods=["POST"])
@login_required
def email(req_id):
    item = db.session.get(WebsiteRequest, req_id) or abort(404)
    subject = request.form.get("subject", "").strip()[:255]
    body = request.form.get("body", "").strip()
    if not subject or not body:
        flash("An email needs a subject and a message.", "error")
        return redirect(url_for("inbox.detail", req_id=item.id) + "#email")
    msg = EmailMessage(request_id=item.id, to=item.email, subject=subject, body=body, sent_by_id=current_user.id)
    try:
        msg.provider_id = emailer.send_email(item.email, subject, body, reply_to=current_user.email)
        msg.status = "sent"
        if item.status == "new":
            item.status = "contacted"
        flash(f"Email sent to {item.email}.", "ok")
    except RuntimeError as e:
        msg.status, msg.error = "failed", str(e)
        flash(f"Email not sent. {e}", "error")
    db.session.add(msg)
    db.session.commit()
    return redirect(url_for("inbox.detail", req_id=item.id) + "#email")


@bp.route("/manual", methods=["POST"])
@login_required
def manual():
    """Log a request that came in by phone or email."""
    item = _from_form(request.form)
    if item is None:
        flash("Name and email are required.", "error")
    else:
        db.session.add(item)
        db.session.commit()
        flash("Request added.", "ok")
    return redirect(url_for("inbox.index"))


public_bp = Blueprint("public", __name__)


@public_bp.route("/api/enquiry", methods=["POST"])
def enquiry():
    """Receives the contact form on /contact/ and files it in the requests inbox.

    The form is public, so this only accepts short, plain fields and silently
    drops submissions that fill the hidden "website" honeypot field (bots).
    """
    data = request.get_json(silent=True) or request.form
    if (data.get("website") or "").strip():
        return jsonify(status="received"), 201
    item = _from_form(data)
    if item is None:
        return jsonify(error="Please give your name and a valid email."), 400
    db.session.add(item)
    db.session.commit()
    return jsonify(status="received"), 201


def _from_form(data):
    name = (data.get("name") or "").strip()[:200]
    email = (data.get("email") or "").strip()[:255]
    if not name or "@" not in email:
        return None
    product = (data.get("product") or "").strip().lower()
    product = product if product in PRODUCTS else None
    service = "product enquiry" if product else (data.get("service") or "data science consulting").strip().lower()
    if service not in WebsiteRequest.SERVICES:
        service = "other"
    return WebsiteRequest(
        name=name,
        email=email,
        company=(data.get("company") or "").strip()[:200],
        phone=(data.get("phone") or "").strip()[:50],
        service=service,
        message=(data.get("message") or "").strip()[:5000],
        product=product,
    )
