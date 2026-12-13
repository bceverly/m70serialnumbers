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

"""Web forms."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    Form,
    HiddenField,
    IntegerField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import (
    DataRequired,
    Length,
    NumberRange,
    Optional,
    Regexp,
    ValidationError,
)

FIRST_PRODUCTION_YEAR = 1970
IMAGE_TYPES = ["jpg", "jpeg", "png", "webp"]
LETTER = Regexp(r"^[A-Za-z]$", message="Enter a single letter, or leave it blank.")
THREE_DIGITS = Regexp(r"^\d{3}$", message="Enter exactly three digits.")


DATE_CODE = Regexp(
    r"^[A-Za-z0-9 ./-]*$",
    message="Use only letters, digits, spaces, dots, slashes and dashes.",
)


TRIGGER_PULL = Regexp(
    r"^\d{1,2}(\.\d{1,2})?$", message="Enter the weight in pounds, e.g. 5.5."
)
MIN_TRIGGER_PULL_LB = 1
MAX_TRIGGER_PULL_LB = 25
MARKING = Regexp(
    r"^[A-Za-z0-9 ./#-]*$",
    message="Use only letters, digits, spaces, dots, slashes, dashes and #.",
)
MARKING_HINT = (
    "If it repeats your full serial number, keep the first three digits and "
    "replace the rest with x, e.g. D-240xxx."
)


def _marking_field(label: str) -> StringField:
    return StringField(
        label, filters=[_strip], validators=[Optional(), Length(max=32), MARKING]
    )


def clean_text(value: str | None) -> str | None:
    """Normalize Unicode and drop invisible or control characters.

    Output is always escaped when shown, and the database is only reached with
    bound parameters; this keeps stored text plain and readable as well, so
    nothing hidden can ride along into pages or the review email.
    """
    if not isinstance(value, str):
        return value
    value = unicodedata.normalize("NFC", value).replace("\r\n", "\n")
    # Drops control (NUL, escapes), format (zero-width, bidirectional
    # overrides), surrogate and private-use characters; keeps newline and tab.
    value = "".join(
        ch
        for ch in value
        if ch in "\n\t" or unicodedata.category(ch) not in {"Cc", "Cf", "Cs", "Co"}
    )
    return value.strip()


def _strip(value: str | None) -> str | None:
    value = clean_text(value)
    return " ".join(value.split()) if value else value


def _upper(value: str | None) -> str | None:
    value = _strip(value)
    return value.upper() if value else value


def reveals_serial(marking: str, first3: str | None) -> bool:
    """Whether a marking repeats the serial number beyond its first three digits.

    Electropencil numbers are often the pistol's own serial. The site keeps
    only the first three digits of a serial, so a run of digits that starts
    with those three and goes on is refused, and the owner is asked to mask
    it (D-240xxx). Other numbers, such as a part's own 9487, are kept.
    """
    if not first3:
        return False
    return any(
        len(run) > 3 and run.startswith(first3) for run in re.findall(r"\d+", marking)
    )


class RegisterForm(FlaskForm):
    """Register a pistol."""

    serial_letter = StringField(
        "Serial letter prefix", filters=[_upper], validators=[Optional(), LETTER]
    )
    serial_first3 = StringField(
        "First three digits of the serial number",
        filters=[_strip],
        validators=[DataRequired(), THREE_DIGITS],
    )
    serial_digit_count = IntegerField(
        "Total number of digits in the serial number",
        validators=[DataRequired(), NumberRange(min=3, max=10)],
    )
    date_code = StringField(
        "Date code (bottom of the magazine well)",
        filters=[_strip],
        validators=[Optional(), Length(max=32), DATE_CODE],
    )
    production_year = IntegerField(
        "Year of production, if known", validators=[Optional()]
    )
    frame_marking = _marking_field("Frame (inside the magazine well)")
    slide_marking = _marking_field("Slide (underside, in the barrel channel)")
    barrel_marking = _marking_field("Barrel")
    fire_control_marking = _marking_field("Fire control group")
    # Text, not FloatField: float() would accept "nan" and "inf", which slip
    # past range checks. The pattern allows only plain numbers.
    trigger_pull = StringField(
        "Trigger pull weight, in pounds",
        filters=[_strip],
        validators=[
            Optional(),
            TRIGGER_PULL,
        ],
    )
    notes = TextAreaField(
        "Other notes", filters=[clean_text], validators=[Optional(), Length(max=2000)]
    )
    left_photo = FileField(
        "Photo of the left side (optional)",
        validators=[FileAllowed(IMAGE_TYPES, "Photos must be JPEG, PNG or WebP.")],
    )
    right_photo = FileField(
        "Photo of the right side (optional)",
        validators=[FileAllowed(IMAGE_TYPES, "Photos must be JPEG, PNG or WebP.")],
    )
    # A field people cannot see; anything filling it in is a bot.
    website = StringField("Leave this empty")
    captcha_id = HiddenField()
    captcha = StringField(
        "Type the characters shown in the picture",
        filters=[_strip],
        validators=[DataRequired(message="Type the characters from the picture.")],
    )
    submit = SubmitField("Submit for review")

    MARKING_FIELDS = (
        "frame_marking",
        "slide_marking",
        "barrel_marking",
        "fire_control_marking",
    )

    def validate(self, extra_validators=None) -> bool:
        """Field checks, then: no marking may give away the full serial."""
        valid = super().validate(extra_validators)
        for name in self.MARKING_FIELDS:
            field = getattr(self, name)
            if field.data and reveals_serial(field.data, self.serial_first3.data):
                field.errors = [*field.errors, MARKING_HINT]
                valid = False
        return valid

    @property
    def trigger_pull_lb(self) -> float | None:
        """The validated trigger pull as a number of pounds, or None."""
        return float(self.trigger_pull.data) if self.trigger_pull.data else None

    def validate_trigger_pull(self, field: StringField) -> None:
        """A believable measurement for a pistol trigger."""
        if not field.data or not TRIGGER_PULL.regex.match(field.data):
            return
        if not MIN_TRIGGER_PULL_LB <= float(field.data) <= MAX_TRIGGER_PULL_LB:
            raise ValidationError(
                f"Enter a weight between {MIN_TRIGGER_PULL_LB} and "
                f"{MAX_TRIGGER_PULL_LB} pounds."
            )

    def validate_production_year(self, field: IntegerField) -> None:
        """The year must fall within the pistol's production history."""
        if field.data is None:
            return
        latest = date.today().year
        if not FIRST_PRODUCTION_YEAR <= field.data <= latest:
            raise ValidationError(
                f"Enter a year between {FIRST_PRODUCTION_YEAR} and {latest}."
            )


class SearchForm(Form):
    """Find where a partial serial falls among the registered examples.

    A read-only GET form, so a plain WTForms form: it changes nothing, and a
    CSRF token in the address would leak into links and bookmarks.
    """

    letter = StringField(
        "Letter prefix", filters=[_upper], validators=[Optional(), LETTER]
    )
    first3 = StringField(
        "First three digits",
        filters=[_strip],
        validators=[DataRequired(), THREE_DIGITS],
    )
    digit_count = IntegerField(
        "Total digits", validators=[Optional(), NumberRange(min=3, max=10)]
    )


class ReviewForm(FlaskForm):
    """Approve or delete a pending registration."""

    approve = SubmitField("Approve")
    delete = SubmitField("Delete")
