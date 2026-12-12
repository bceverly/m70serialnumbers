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

"""Photo handling."""

import io
import re

import pytest
from PIL import Image, ImageCms, PngImagePlugin

from m70serialnumbers import photos
from m70serialnumbers.photos import (
    MAX_DIMENSION,
    NAME_PATTERN,
    PhotoError,
    delete_photo,
    save_photo,
)
from tests.conftest import jpeg_bytes


def test_save_reencodes_and_strips_metadata(tmp_path):
    """Saved photos are fresh JPEGs with no EXIF (and so no GPS)."""
    source = io.BytesIO()
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"
    Image.new("RGB", (40, 30)).save(source, "JPEG", exif=exif)
    source.seek(0)

    name = save_photo(source, tmp_path / "photos")
    assert re.match(NAME_PATTERN, name)
    with Image.open(tmp_path / "photos" / name) as saved:
        assert saved.format == "JPEG"
        assert not saved.getexif()


def test_large_photos_are_shrunk(tmp_path):
    """Nothing is stored bigger than the maximum dimension."""
    name = save_photo(jpeg_bytes((MAX_DIMENSION + 500, 100)), tmp_path)
    with Image.open(tmp_path / name) as saved:
        assert max(saved.size) == MAX_DIMENSION


def test_png_with_transparency_is_converted(tmp_path):
    """Any readable format becomes an RGB JPEG."""
    source = io.BytesIO()
    Image.new("RGBA", (10, 10)).save(source, "PNG")
    source.seek(0)
    with Image.open(tmp_path / save_photo(source, tmp_path)) as saved:
        assert saved.mode == "RGB"


def test_not_an_image(tmp_path):
    """Garbage is refused."""
    with pytest.raises(PhotoError):
        save_photo(io.BytesIO(b"<?php echo 1; ?>"), tmp_path)


def test_exif_rotation_is_applied(tmp_path):
    """A phone photo marked "rotate 90" is stored upright."""
    source = io.BytesIO()
    exif = Image.Exif()
    exif[0x0112] = 6  # Orientation: rotate 90 clockwise to display
    Image.new("RGB", (40, 20)).save(source, "JPEG", exif=exif)
    source.seek(0)
    with Image.open(tmp_path / save_photo(source, tmp_path)) as saved:
        assert saved.size == (20, 40)


def test_jpeg_is_scaled_while_decoding(tmp_path, monkeypatch):
    """A JPEG far above the pixel limit is still accepted: draft() shrinks it."""
    # 12 MP at full size; only passes because the decoder scales to 3 MP.
    monkeypatch.setattr(photos, "MAX_DECODED_PIXELS", 4_000_000)
    name = save_photo(jpeg_bytes((4000, 3000)), tmp_path)
    with Image.open(tmp_path / name) as saved:
        assert max(saved.size) == MAX_DIMENSION


def test_oversized_png_is_refused_politely(tmp_path, monkeypatch):
    """Formats that cannot be scaled while decoding have a size limit."""
    monkeypatch.setattr(photos, "MAX_DECODED_PIXELS", 100)
    source = io.BytesIO()
    Image.new("RGB", (20, 20)).save(source, "PNG")
    source.seek(0)
    with pytest.raises(PhotoError, match="too large"):
        save_photo(source, tmp_path)


def test_tiff_is_refused(tmp_path):
    """Only JPEG, PNG and WebP are decoded."""
    source = io.BytesIO()
    Image.new("RGB", (10, 10)).save(source, "TIFF")
    source.seek(0)
    with pytest.raises(PhotoError):
        save_photo(source, tmp_path)


def test_delete_photo(tmp_path):
    """Deleting is quiet about missing files and empty names."""
    name = save_photo(jpeg_bytes(), tmp_path)
    delete_photo(tmp_path, name)
    assert not (tmp_path / name).exists()
    delete_photo(tmp_path, name)
    delete_photo(tmp_path, None)


METADATA_XMP = (
    b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF '
    b'xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"><rdf:Description '
    b'xmlns:dc="http://purl.org/dc/elements/1.1/" dc:creator="SECRET-OWNER"/>'
    b"</rdf:RDF></x:xmpmeta>"
)


def _metadata_exif() -> Image.Exif:
    exif = Image.Exif()
    exif[0x010F] = "SECRET-MAKE"
    exif[0x013B] = "SECRET-ARTIST"
    exif[0x8825] = {1: "N", 2: (40.0, 26.0, 46.0), 3: "W", 4: (79.0, 58.0, 56.0)}
    return exif


def _jpeg_with_everything() -> io.BytesIO:
    source = io.BytesIO()
    Image.new("RGB", (60, 40), (120, 80, 40)).save(
        source,
        "JPEG",
        exif=_metadata_exif(),
        xmp=METADATA_XMP,
        comment=b"SECRET-COMMENT",
        icc_profile=ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes(),
    )
    source.seek(0)
    return source


def _png_with_text() -> io.BytesIO:
    info = PngImagePlugin.PngInfo()
    info.add_text("Author", "SECRET-OWNER")
    info.add_itxt("XML:com.adobe.xmp", METADATA_XMP.decode())
    source = io.BytesIO()
    Image.new("RGB", (60, 40)).save(source, "PNG", pnginfo=info, exif=_metadata_exif())
    source.seek(0)
    return source


def _webp_with_metadata() -> io.BytesIO:
    source = io.BytesIO()
    Image.new("RGB", (60, 40)).save(
        source, "WEBP", exif=_metadata_exif(), xmp=METADATA_XMP
    )
    source.seek(0)
    return source


@pytest.mark.parametrize(
    "make_source", [_jpeg_with_everything, _png_with_text, _webp_with_metadata]
)
def test_no_metadata_of_any_kind_survives(tmp_path, make_source):
    """EXIF, GPS, XMP, ICC profiles, comments and text chunks are all gone."""
    source = make_source()
    assert b"SECRET" in source.getvalue()
    saved = tmp_path / save_photo(source, tmp_path)
    data = saved.read_bytes()
    for marker in (b"SECRET", b"Exif", b"xmpmeta", b"ICC_PROFILE"):
        assert marker not in data, marker
    with Image.open(saved) as image:
        assert not image.getexif()
        assert "comment" not in image.info
        assert "icc_profile" not in image.info
        assert {name for name, _ in image.applist} <= {"APP0"}
