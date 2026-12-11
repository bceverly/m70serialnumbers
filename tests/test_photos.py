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
from PIL import Image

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
