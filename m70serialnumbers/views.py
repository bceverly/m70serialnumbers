"""Page handlers."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from pathlib import Path

from flask import (
    Blueprint,
    abort,
    current_app,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    url_for,
)
from sqlalchemy import select, text
from werkzeug.datastructures import FileStorage
from werkzeug.wrappers import Response

from . import queries
from .config import Settings
from .db import get_session
from .forms import RegisterForm, ReviewForm, SearchForm
from .mailer import send_review_email
from .models import Pistol, utcnow
from .photos import PhotoError, delete_photo, save_photo

bp = Blueprint("main", __name__)
SIDES = ("left", "right")


def settings() -> Settings:
    """The settings the app was created with."""
    return current_app.config["M70_SETTINGS"]


def hash_token(token: str) -> str:
    """Review links are stored hashed, like passwords."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _pistol_for_token(token: str) -> Pistol:
    if len(token) > 128:
        abort(404)
    wanted = hash_token(token)
    pistol = get_session().scalar(
        select(Pistol).where(Pistol.review_token_hash == wanted)
    )
    if pistol is None or not hmac.compare_digest(pistol.review_token_hash, wanted):
        abort(404)
    return pistol


def _send_photo(pistol: Pistol, side: str) -> Response:
    if side not in SIDES:
        abort(404)
    name = pistol.photo_name(side)
    if not name:
        abort(404)
    response = send_from_directory(settings().upload_path, name, mimetype="image/jpeg")
    response.headers["Cache-Control"] = "private, max-age=3600"
    return response


@bp.get("/")
def index() -> str:
    """Home page: what the site is for, the counts and the year list."""
    session = get_session()
    return render_template(
        "index.html",
        total=queries.approved_count(session),
        years=queries.years_with_examples(session),
        search_form=SearchForm(formdata=None),
    )


@bp.get("/healthz")
def healthz() -> tuple[str, int, dict[str, str]]:
    """Liveness check for monitoring: answers only if the database does."""
    get_session().execute(text("SELECT 1"))
    return "ok", 200, {"Content-Type": "text/plain"}


@bp.route("/register", methods=["GET", "POST"])
def register() -> str | Response:
    """Registration form."""
    form = RegisterForm()
    if not form.validate_on_submit():
        return render_template("register.html", form=form)
    if form.website.data:
        # Bots get the same answer as people, so they learn nothing.
        return redirect(url_for("main.submitted"))

    upload_path = settings().upload_path
    saved: dict[str, str | None] = {}
    try:
        for side in SIDES:
            upload: FileStorage | None = getattr(form, f"{side}_photo").data
            saved[side] = (
                save_photo(upload.stream, upload_path)
                if upload and upload.filename
                else None
            )
    except PhotoError as exc:
        for name in saved.values():
            delete_photo(upload_path, name)
        form.left_photo.errors = [*form.left_photo.errors, str(exc)]
        return render_template("register.html", form=form)

    token = secrets.token_urlsafe(32)
    pistol = Pistol(
        serial_letter=form.serial_letter.data or None,
        serial_first3=form.serial_first3.data,
        serial_digit_count=form.serial_digit_count.data,
        date_code=form.date_code.data or None,
        production_year=form.production_year.data,
        notes=form.notes.data or None,
        left_photo=saved["left"],
        right_photo=saved["right"],
        review_token_hash=hash_token(token),
    )
    session = get_session()
    session.add(pistol)
    session.commit()

    review_url = settings().public_url + url_for("main.review", token=token)
    send_review_email(settings().email, pistol, review_url)
    return redirect(url_for("main.submitted"))


@bp.get("/submitted")
def submitted() -> str:
    """Thank-you page after registering."""
    return render_template("submitted.html")


@bp.get("/search")
def search() -> str:
    """Closest registered examples to a partial serial number."""
    form = SearchForm(request.args)
    results = None
    if request.args and form.validate():
        results = queries.closest_pistols(
            get_session(),
            form.letter.data or None,
            form.first3.data,
            form.digit_count.data,
        )
    return render_template("search.html", form=form, results=results)


@bp.get("/year/<int:year>")
def year(year: int) -> str:  # pylint: disable=redefined-outer-name
    """Every approved pistol from one production year, paged."""
    page_number = request.args.get("page", 1, type=int) or 1
    page = queries.pistols_for_year(
        get_session(), year, page_number, settings().page_size
    )
    if page.total == 0:
        abort(404)
    return render_template("year.html", year=year, page=page)


@bp.get("/pistol/<int:pistol_id>")
def pistol_detail(pistol_id: int) -> str:
    """One approved pistol."""
    pistol = get_session().get(Pistol, pistol_id)
    if pistol is None or not pistol.approved:
        abort(404)
    return render_template("pistol.html", pistol=pistol)


@bp.get("/photo/<int:pistol_id>/<side>")
def photo(pistol_id: int, side: str) -> Response:
    """A photo of an approved pistol."""
    pistol = get_session().get(Pistol, pistol_id)
    if pistol is None or not pistol.approved:
        abort(404)
    return _send_photo(pistol, side)


@bp.route("/review/<token>", methods=["GET", "POST"])
def review(token: str) -> str | Response:
    """Administrator's page, reached from the emailed link."""
    pistol = _pistol_for_token(token)
    form = ReviewForm()
    if form.validate_on_submit():
        session = get_session()
        if form.approve.data:
            pistol.approved = True
            pistol.approved_at = utcnow()
            session.commit()
            flash("Approved. The listing is now public.")
            return redirect(url_for("main.review", token=token))
        if form.delete.data:
            upload_path: Path = settings().upload_path
            for side in SIDES:
                delete_photo(upload_path, pistol.photo_name(side))
            session.delete(pistol)
            session.commit()
            return render_template("review_deleted.html")
    return render_template("review.html", pistol=pistol, form=form, token=token)


@bp.get("/review/<token>/photo/<side>")
def review_photo(token: str, side: str) -> Response:
    """A photo of a listing that may not be approved yet."""
    return _send_photo(_pistol_for_token(token), side)
