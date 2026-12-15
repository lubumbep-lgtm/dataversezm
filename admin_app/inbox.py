"""Requests that come in through the website contact form (mainly data science consulting)."""

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for
from flask_login import login_required

from .models import User, WebsiteRequest, db
from .utils import parse_int

bp = Blueprint("inbox", __name__, url_prefix="/requests")


@bp.route("/")
@login_required
def index():
    status = request.args.get("status", "open")
    service = request.args.get("service", "")
    q = WebsiteRequest.query
    if status == "open":
        q = q.filter(WebsiteRequest.status.notin_(["won", "lost"]))
    elif status in WebsiteRequest.STATUSES:
        q = q.filter_by(status=status)
    if service:
        q = q.filter_by(service=service)
    items = q.order_by(WebsiteRequest.received_at.desc()).all()
    counts = {s: WebsiteRequest.query.filter_by(status=s).count() for s in WebsiteRequest.STATUSES}
    return render_template(
        "requests.html", items=items, status=status, service=service, counts=counts, WR=WebsiteRequest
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
    return render_template("request_detail.html", item=item, users=users, WR=WebsiteRequest)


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
    service = (data.get("service") or "data science consulting").strip().lower()
    if service not in WebsiteRequest.SERVICES:
        service = "other"
    return WebsiteRequest(
        name=name,
        email=email,
        company=(data.get("company") or "").strip()[:200],
        phone=(data.get("phone") or "").strip()[:50],
        service=service,
        message=(data.get("message") or "").strip()[:5000],
    )
