import secrets

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .models import User, db
from .utils import admin_required

bp = Blueprint("admin", __name__, url_prefix="/team")


@bp.route("/")
@login_required
def index():
    users = User.query.order_by(User.active.desc(), User.name).all()
    return render_template("team.html", users=users)


@bp.route("/new", methods=["POST"])
@login_required
@admin_required
def create():
    email = request.form.get("email", "").strip().lower()
    name = request.form.get("name", "").strip()
    if not name or "@" not in email:
        flash("Name and a valid email are required.", "error")
        return redirect(url_for("admin.index"))
    if User.query.filter_by(email=email).first():
        flash("Someone already has that email.", "error")
        return redirect(url_for("admin.index"))
    password = secrets.token_urlsafe(9)
    user = User(email=email, name=name, is_admin=bool(request.form.get("is_admin")))
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    flash(f"Account created for {name}. Temporary password: {password} (share it privately; they can change it under My account).", "ok")
    return redirect(url_for("admin.index"))


@bp.route("/<int:user_id>/toggle", methods=["POST"])
@login_required
@admin_required
def toggle(user_id):
    user = db.session.get(User, user_id) or abort(404)
    if user.id == current_user.id:
        flash("You can't disable your own account.", "error")
    else:
        user.active = not user.active
        db.session.commit()
        flash(f"{user.name} {'enabled' if user.active else 'disabled'}.", "ok")
    return redirect(url_for("admin.index"))


@bp.route("/<int:user_id>/reset", methods=["POST"])
@login_required
@admin_required
def reset(user_id):
    user = db.session.get(User, user_id) or abort(404)
    password = secrets.token_urlsafe(9)
    user.set_password(password)
    db.session.commit()
    flash(f"New temporary password for {user.name}: {password}", "ok")
    return redirect(url_for("admin.index"))
