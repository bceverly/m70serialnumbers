# Copyright (c) 2026 Bryan C. Everly
# All rights reserved.
# SPDX-License-Identifier: BSD-3-Clause
#
# Redistribution and use in source and binary forms, with or without
# modification, are permitted provided that the following conditions are met:
#
# 1. Redistributions of source code must retain the above copyright notice, this
#    list of conditions and the following disclaimer.
#
# 2. Redistributions in binary form must reproduce the above copyright notice,
#    this list of conditions and the following disclaimer in the documentation
#    and/or other materials provided with the distribution.
#
# 3. Neither the name of the copyright holder nor the names of its
#    contributors may be used to endorse or promote products derived from
#    this software without specific prior written permission.
#
# THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
# AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
# IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
# DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
# FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
# DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
# SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
# CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
# OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
# OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

"""Page handlers."""

from __future__ import annotations

import hashlib
import re
import hmac
import secrets
from pathlib import Path

from flask import (
    Blueprint,
    Response as FlaskResponse,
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

from . import captcha, charts, queries
from .config import Settings
from .dating import likely_digit_count
from .db import get_session
from .forms import RegisterForm, ReviewForm, SearchForm
from .mailer import send_review_email
from .models import Pistol, date_code_year, utcnow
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
        decades=queries.year_grid(session),
        unknown=queries.unknown_year_count(session),
        estimated_count=queries.estimated_count(session),
        search_form=SearchForm(formdata=None),
    )


@bp.get("/where-to-look")
def where_to_look() -> str:
    """Where the serial, date code and electropencil numbers are on the pistol."""
    return render_template("where_to_look.html")


@bp.get("/information")
def information() -> str:
    """What the recorded pistols show about dates, prefixes and markings."""
    session = get_session()
    model = queries.dating_model(session)
    pistols = queries.approved_pistols(session)
    return render_template(
        "information.html",
        total=len(pistols),
        model=model,
        accuracy=model.accuracy(),
        years=model.year_table(),
        date_chart=charts.date_chart(model),
        prefix_chart=charts.prefix_chart(pistols),
        pencil=queries.pencil_rows(session),
    )


@bp.get("/date")
def date_your_pistol() -> str:
    """Estimate when a pistol was made from the start of its serial."""
    form = SearchForm(request.args)
    term = estimate = None
    if request.args and form.validate():
        term = queries.SearchTerm(
            form.letter.data or None,
            form.first3.data,
            form.digit_count.data or likely_digit_count(form.first3.data),
        )
        estimate = queries.dating_model(get_session()).estimate(
            term.letter, term.first3, term.digit_count
        )
    return render_template(
        "date.html",
        form=form,
        term=term,
        estimate=estimate,
        digits_assumed=form.digit_count.data is None,
    )


@bp.get("/favicon.ico")
def favicon() -> Response:
    """Browsers ask for /favicon.ico whatever the page says."""
    response = send_from_directory(
        Path(current_app.root_path) / "static",
        "favicon.ico",
        mimetype="image/vnd.microsoft.icon",
    )
    response.headers["Cache-Control"] = "public, max-age=604800"
    return response


@bp.get("/healthz")
def healthz() -> tuple[str, int, dict[str, str]]:
    """Liveness check for monitoring: answers only if the database does."""
    get_session().execute(text("SELECT 1"))
    return "ok", 200, {"Content-Type": "text/plain"}


def _render_register(form: RegisterForm) -> str:
    """Show the form with a fresh captcha (an answered one is used up)."""
    challenge = captcha.new_challenge(get_session())
    form.captcha_id.data = challenge.id
    form.captcha.data = ""
    return render_template("register.html", form=form)


def render_expired_register() -> str:
    """The registration form after its CSRF token was refused.

    The entries come back (photos must be attached again) with the form's
    errors, which include the expired token, so the page says what happened.
    """
    form = RegisterForm()
    form.validate()
    if not form.csrf_token.errors:
        # The token was fine but the request was refused for another reason
        # (over HTTPS, a missing or foreign Referer). Say so all the same.
        form.csrf_token.errors = ["refused"]
    return _render_register(form)


def _save_photos(form: RegisterForm) -> dict[str, str | None] | None:
    """Save the uploaded photos; None (and none kept) if one is refused."""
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
        return None
    return saved


def _registration_digest(form: RegisterForm) -> str:
    """Identifies what was entered, photos included, to spot a repeated form."""
    digest = hashlib.sha256()
    for field in form:
        if field.name in {"csrf_token", "captcha", "captcha_id", "submit"}:
            continue
        digest.update(f"\0{field.name}\0".encode("utf-8"))
        if isinstance(field.data, FileStorage):
            digest.update((field.data.filename or "").encode("utf-8", "replace"))
            digest.update(hashlib.file_digest(field.data.stream, "sha256").digest())
            field.data.stream.seek(0)
        else:
            digest.update(repr(field.data).encode("utf-8", "replace"))
    return digest.hexdigest()


@bp.route("/register", methods=["GET", "POST"])
def register() -> str | Response:
    """Registration form."""
    form = RegisterForm()
    if not form.validate_on_submit():
        return _render_register(form)
    session = get_session()
    digest = _registration_digest(form)
    if form.website.data or captcha.was_used_for(session, form.captcha_id.data, digest):
        # Bots get the same answer as people, so they learn nothing. A form
        # sent twice, e.g. by a double click, is already saved.
        return redirect(url_for("main.submitted"))
    if not captcha.check_answer(session, form.captcha_id.data, form.captcha.data):
        form.captcha.errors = [
            "That did not match the picture. Please try the new one below."
        ]
        return _render_register(form)

    saved = _save_photos(form)
    if saved is None:
        captcha.discard(session, form.captcha_id.data)
        return _render_register(form)

    token = secrets.token_urlsafe(32)
    pistol = Pistol(
        serial_letter=form.serial_letter.data or None,
        serial_first3=form.serial_first3.data,
        serial_digit_count=form.serial_digit_count.data,
        caliber=form.caliber.data,
        date_code=form.date_code.data or None,
        # Left blank, the year comes from the date code when that can be read.
        production_year=form.production_year.data
        or date_code_year(form.date_code.data),
        trigger_pull_lb=form.trigger_pull_lb,
        notes=form.notes.data or None,
        frame_marking=form.frame_marking.data or None,
        slide_marking=form.slide_marking.data or None,
        barrel_marking=form.barrel_marking.data or None,
        fire_control_marking=form.fire_control_marking.data or None,
        left_photo=saved["left"],
        right_photo=saved["right"],
        review_token_hash=hash_token(token),
    )
    if not captcha.claim(session, form.captcha_id.data, digest):
        # An identical request, handled at the same moment, got there first.
        session.rollback()
        for name in saved.values():
            delete_photo(settings().upload_path, name)
        return redirect(url_for("main.submitted"))
    session.add(pistol)
    session.commit()

    review_url = settings().public_url + url_for("main.review", token=token)
    send_review_email(settings().email, pistol, review_url)
    return redirect(url_for("main.submitted"))


@bp.get("/captcha/<challenge_id>.png")
def captcha_image(challenge_id: str) -> FlaskResponse:
    """The picture for a captcha challenge that is still open."""
    if not re.match(captcha.ID_PATTERN, challenge_id):
        abort(404)
    challenge = captcha.find_challenge(get_session(), challenge_id)
    if challenge is None:
        abort(404)
    response = FlaskResponse(captcha.render_png(challenge.answer), mimetype="image/png")
    response.headers["Cache-Control"] = "no-store"
    return response


@bp.get("/submitted")
def submitted() -> str:
    """Thank-you page after registering."""
    return render_template("submitted.html")


@bp.get("/search")
def search() -> str:
    """Where a partial serial falls among the registered examples."""
    form = SearchForm(request.args)
    page = term = None
    query: dict[str, str | int] = {}
    if request.args and form.validate():
        term = queries.SearchTerm(
            form.letter.data or None,
            form.first3.data,
            form.digit_count.data or queries.DEFAULT_DIGIT_COUNT,
        )
        page = queries.search_page(
            get_session(),
            term,
            request.args.get("page", type=int),
            settings().page_size,
        )
        # The search terms, carried by the pager links.
        query = {
            name: value
            for name, value in (
                ("letter", form.letter.data),
                ("first3", form.first3.data),
                ("digit_count", form.digit_count.data),
            )
            if value
        }
    return render_template(
        "search.html",
        form=form,
        page=page,
        term=term,
        query=query,
        estimated=queries.estimated_years(get_session()) if page else {},
    )


def _year_page(wanted: int | None) -> str:
    """One page of a year's pistols, or of those with no known year (None)."""
    page_number = request.args.get("page", 1, type=int) or 1
    session = get_session()
    page = queries.pistols_for_year(session, wanted, page_number, settings().page_size)
    if page.total == 0:
        abort(404)
    return render_template(
        "year.html",
        year=wanted,
        page=page,
        estimated=queries.estimated_years(session),
    )


@bp.get("/year/<int:year>")
def year(year: int) -> str:  # pylint: disable=redefined-outer-name
    """Every approved pistol from one production year, paged."""
    return _year_page(year)


@bp.get("/year/unknown")
def year_unknown() -> str:
    """Every approved pistol that cannot be put under a single year."""
    return _year_page(None)


@bp.get("/pistol/<int:pistol_id>")
def pistol_detail(pistol_id: int) -> str:
    """One approved pistol."""
    pistol = get_session().get(Pistol, pistol_id)
    if pistol is None or not pistol.approved:
        abort(404)
    return render_template(
        "pistol.html",
        pistol=pistol,
        estimated=queries.estimated_years(get_session()),
    )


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
    return render_template(
        "review.html",
        pistol=pistol,
        form=form,
        token=token,
        estimated=queries.estimated_years(get_session(), include=[pistol.id]),
    )


@bp.get("/review/<token>/photo/<side>")
def review_photo(token: str, side: str) -> Response:
    """A photo of a listing that may not be approved yet."""
    return _send_photo(_pistol_for_token(token), side)
