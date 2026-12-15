from datetime import date, datetime, time

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import or_

from .models import PRODUCTS, Appointment, Task, User, WebsiteRequest, db
from .utils import parse_date, parse_int

bp = Blueprint("tasks", __name__)


@bp.route("/")
@login_required
def today():
    today_ = date.today()
    my_tasks = (
        Task.query.filter(Task.assignee_id == current_user.id, Task.status != "done")
        .filter(or_(Task.due_date <= today_, Task.due_date.is_(None)))
        .order_by(Task.due_date.is_(None), Task.due_date, Task.priority.desc())
        .all()
    )
    start = datetime.combine(today_, time.min)
    end = datetime.combine(today_, time.max)
    appointments = (
        Appointment.query.filter(Appointment.start.between(start, end))
        .order_by(Appointment.start)
        .all()
    )
    new_requests = WebsiteRequest.query.filter_by(status="new").count()
    from .clients import ending_soon

    return render_template(
        "today.html", tasks=my_tasks, appointments=appointments, new_requests=new_requests, today=today_,
        ending=ending_soon(),
    )


@bp.route("/tasks")
@login_required
def index():
    who = request.args.get("who", "all")
    status = request.args.get("status", "open")
    q = Task.query
    if who == "me":
        q = q.filter(Task.assignee_id == current_user.id)
    elif who == "by_me":
        q = q.filter(Task.created_by_id == current_user.id)
    if status == "open":
        q = q.filter(Task.status != "done")
    elif status in Task.STATUSES:
        q = q.filter(Task.status == status)
    tasks = q.order_by(Task.due_date.is_(None), Task.due_date).all()
    users = User.query.filter_by(active=True).order_by(User.name).all()
    return render_template("tasks.html", tasks=tasks, users=users, who=who, status=status, Task=Task)


def _fill(task: Task) -> bool:
    title = request.form.get("title", "").strip()
    if not title:
        flash("A task needs a title.", "error")
        return False
    task.title = title
    task.notes = request.form.get("notes", "").strip()
    task.due_date = parse_date(request.form.get("due_date"))
    task.priority = request.form.get("priority") if request.form.get("priority") in Task.PRIORITIES else "normal"
    assignee = parse_int(request.form.get("assignee_id"))
    task.assignee_id = assignee if assignee and db.session.get(User, assignee) else None
    if request.form.get("status") in Task.STATUSES:
        task.status = request.form["status"]
    if "product" in request.form:
        task.product = request.form["product"] if request.form["product"] in PRODUCTS else None
    return True


@bp.route("/tasks/new", methods=["POST"])
@login_required
def create():
    task = Task(created_by_id=current_user.id)
    if _fill(task):
        db.session.add(task)
        db.session.commit()
        flash("Task added.", "ok")
    return redirect(request.referrer or url_for("tasks.index"))


@bp.route("/tasks/<int:task_id>", methods=["GET", "POST"])
@login_required
def edit(task_id):
    task = db.session.get(Task, task_id) or abort(404)
    if request.method == "POST":
        if _fill(task):
            db.session.commit()
            flash("Task saved.", "ok")
            return redirect(url_for("tasks.index"))
    users = User.query.filter_by(active=True).order_by(User.name).all()
    return render_template("task_edit.html", task=task, users=users, Task=Task)


@bp.route("/tasks/<int:task_id>/status", methods=["POST"])
@login_required
def set_status(task_id):
    task = db.session.get(Task, task_id) or abort(404)
    if request.form.get("status") in Task.STATUSES:
        task.status = request.form["status"]
        db.session.commit()
    return redirect(request.referrer or url_for("tasks.index"))


@bp.route("/tasks/<int:task_id>/delete", methods=["POST"])
@login_required
def delete(task_id):
    task = db.session.get(Task, task_id) or abort(404)
    if task.created_by_id != current_user.id and not current_user.is_admin:
        abort(403)
    db.session.delete(task)
    db.session.commit()
    flash("Task deleted.", "ok")
    return redirect(url_for("tasks.index"))
