from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user

from .models import User, db

bp = Blueprint("auth", __name__)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("tasks.today"))
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and user.active and user.check_password(request.form.get("password", "")):
            login_user(user, remember=bool(request.form.get("remember")))
            next_url = request.args.get("next", "")
            # Only follow local redirects
            if not next_url.startswith("/") or next_url.startswith("//"):
                next_url = url_for("tasks.today")
            return redirect(next_url)
        flash("Wrong email or password.", "error")
    no_accounts = User.query.first() is None
    return render_template("login.html", no_accounts=no_accounts)


@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))


@bp.route("/account", methods=["GET", "POST"])
@login_required
def account():
    if request.method == "POST":
        if not current_user.check_password(request.form.get("current_password", "")):
            flash("Current password is wrong.", "error")
        elif len(request.form.get("new_password", "")) < 8:
            flash("New password must be at least 8 characters.", "error")
        else:
            current_user.set_password(request.form["new_password"])
            db.session.commit()
            flash("Password changed.", "ok")
            return redirect(url_for("auth.account"))
    return render_template("account.html")
