"""One page per product (Zogulitsa, Antchito, Nkuku): its enquiries, tasks and notes."""

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from .models import PRODUCTS, ProductNote, Task, User, WebsiteRequest, db

bp = Blueprint("products", __name__, url_prefix="/products")


def _product_or_404(slug: str) -> str:
    if slug not in PRODUCTS:
        abort(404)
    return slug


@bp.route("/<slug>")
@login_required
def page(slug):
    _product_or_404(slug)
    enquiries = (
        WebsiteRequest.query.filter_by(product=slug).order_by(WebsiteRequest.received_at.desc()).limit(50).all()
    )
    show_done = request.args.get("done") == "1"
    tq = Task.query.filter_by(product=slug)
    if not show_done:
        tq = tq.filter(Task.status != "done")
    tasks = tq.order_by(Task.due_date.is_(None), Task.due_date).all()
    notes = ProductNote.query.filter_by(product=slug).order_by(ProductNote.created_at.desc()).all()
    open_enquiries = sum(1 for e in enquiries if e.status not in ("won", "lost"))
    users = User.query.filter_by(active=True).order_by(User.name).all()
    return render_template(
        "product.html", slug=slug, name=PRODUCTS[slug], enquiries=enquiries, tasks=tasks, notes=notes,
        open_enquiries=open_enquiries, users=users, show_done=show_done, Task=Task,
    )


@bp.route("/<slug>/notes", methods=["POST"])
@login_required
def add_note(slug):
    _product_or_404(slug)
    body = request.form.get("body", "").strip()
    if body:
        db.session.add(ProductNote(product=slug, body=body[:5000], author_id=current_user.id))
        db.session.commit()
        flash("Note added.", "ok")
    return redirect(url_for("products.page", slug=slug) + "#notes")


@bp.route("/<slug>/notes/<int:note_id>/delete", methods=["POST"])
@login_required
def delete_note(slug, note_id):
    note = db.session.get(ProductNote, note_id) or abort(404)
    if note.author_id != current_user.id and not current_user.is_admin:
        abort(403)
    db.session.delete(note)
    db.session.commit()
    flash("Note deleted.", "ok")
    return redirect(url_for("products.page", slug=slug) + "#notes")
