import calendar as cal
from datetime import date, datetime, timedelta

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .models import Appointment, User, db
from .utils import parse_datetime, parse_int

bp = Blueprint("calendar", __name__, url_prefix="/calendar")


@bp.route("/")
@login_required
def month():
    today = date.today()
    year = parse_int(request.args.get("year")) or today.year
    mon = parse_int(request.args.get("month")) or today.month
    if not 1 <= mon <= 12:
        mon = today.month
    weeks = cal.Calendar(firstweekday=0).monthdatescalendar(year, mon)
    start = datetime.combine(weeks[0][0], datetime.min.time())
    end = datetime.combine(weeks[-1][-1] + timedelta(days=1), datetime.min.time())
    by_day: dict[date, list[Appointment]] = {}
    for a in Appointment.query.filter(Appointment.start >= start, Appointment.start < end).order_by(Appointment.start):
        by_day.setdefault(a.start.date(), []).append(a)
    prev_m = (year, mon - 1) if mon > 1 else (year - 1, 12)
    next_m = (year, mon + 1) if mon < 12 else (year + 1, 1)
    users = User.query.filter_by(active=True).order_by(User.name).all()
    return render_template(
        "calendar.html", weeks=weeks, by_day=by_day, year=year, month=mon,
        month_name=cal.month_name[mon], prev_m=prev_m, next_m=next_m, today=today, users=users,
    )


def _fill(a: Appointment) -> bool:
    title = request.form.get("title", "").strip()
    start = parse_datetime(request.form.get("start"))
    if not title or not start:
        flash("An appointment needs a title and a start time.", "error")
        return False
    end = parse_datetime(request.form.get("end"))
    if end and end < start:
        flash("End time is before the start time.", "error")
        return False
    a.title, a.start, a.end = title, start, end
    a.location = request.form.get("location", "").strip()
    a.notes = request.form.get("notes", "").strip()
    owner = parse_int(request.form.get("owner_id"))
    a.owner_id = owner if owner and db.session.get(User, owner) else None
    return True


@bp.route("/new", methods=["POST"])
@login_required
def create():
    a = Appointment(created_by_id=current_user.id)
    if _fill(a):
        db.session.add(a)
        db.session.commit()
        flash("Appointment added.", "ok")
        if request.form.get("back") == "list":
            return redirect(url_for("calendar.appointments"))
        return redirect(url_for("calendar.month", year=a.start.year, month=a.start.month))
    return redirect(request.referrer or url_for("calendar.month"))


@bp.route("/<int:appt_id>", methods=["GET", "POST"])
@login_required
def edit(appt_id):
    a = db.session.get(Appointment, appt_id) or abort(404)
    if request.method == "POST" and _fill(a):
        db.session.commit()
        flash("Appointment saved.", "ok")
        return redirect(url_for("calendar.month", year=a.start.year, month=a.start.month))
    users = User.query.filter_by(active=True).order_by(User.name).all()
    return render_template("appointment_edit.html", a=a, users=users)


@bp.route("/<int:appt_id>/delete", methods=["POST"])
@login_required
def delete(appt_id):
    a = db.session.get(Appointment, appt_id) or abort(404)
    db.session.delete(a)
    db.session.commit()
    flash("Appointment deleted.", "ok")
    return redirect(url_for("calendar.month", year=a.start.year, month=a.start.month))


@bp.route("/appointments")
@login_required
def appointments():
    show = request.args.get("show", "upcoming")
    now = datetime.now()
    q = Appointment.query
    if show == "past":
        q = q.filter(Appointment.start < now).order_by(Appointment.start.desc()).limit(100)
    else:
        today_start = datetime.combine(date.today(), datetime.min.time())
        q = q.filter(Appointment.start >= today_start).order_by(Appointment.start)
    items = q.all()
    groups: dict[date, list[Appointment]] = {}
    for a in items:
        groups.setdefault(a.start.date(), []).append(a)
    users = User.query.filter_by(active=True).order_by(User.name).all()
    return render_template(
        "appointments.html", groups=groups, show=show, users=users, today=date.today(),
        prefill_title=request.args.get("title", "")[:200],
    )
