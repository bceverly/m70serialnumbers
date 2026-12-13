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

"""Accept uploaded photos safely.

Every upload is decoded with Pillow and re-encoded as a fresh JPEG. That
rejects anything that is not really an image, and it throws away all
metadata, including the GPS position a phone camera writes into its photos,
which matters for a site that promises anonymity.
"""

from __future__ import annotations

import secrets
from pathlib import Path
from typing import BinaryIO

from PIL import Image, ImageOps

ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
MAX_DIMENSION = 2000
# Largest image decoded at full size. JPEGs (nearly every phone photo) are
# scaled down while decoding, so this only bites on huge PNG or WebP files;
# 16 MP is about 64 MB in memory, which the smallest droplet can afford.
MAX_DECODED_PIXELS = 16_000_000
MAX_PIXELS = 50_000_000
JPEG_QUALITY = 85
NAME_PATTERN = r"^[0-9a-f]{32}\.jpg$"

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class PhotoError(ValueError):
    """The upload could not be read as an image."""


def _target_size(width: int, height: int) -> tuple[int, int]:
    """The final size, aspect kept; draft() decodes to at least this."""
    scale = min(MAX_DIMENSION / max(width, height, 1), 1.0)
    return max(int(width * scale), 1), max(int(height * scale), 1)


def save_photo(stream: BinaryIO, folder: Path) -> str:
    """Re-encode the uploaded image into folder; return the new file name."""
    try:
        with Image.open(stream, formats=ALLOWED_FORMATS) as original:
            # Memory is the scarce resource here: a 48 MP phone photo decoded
            # at full size needs well over 500 MB. draft() makes the JPEG
            # decoder scale down by 1/2, 1/4 or 1/8 as it reads, and the
            # image is shrunk before it is rotated or converted, so no full
            # size copy is ever made.
            original.draft("RGB", _target_size(*original.size))
            width, height = original.size
            if width * height > MAX_DECODED_PIXELS:
                raise PhotoError(
                    "That photo is too large; please upload a smaller copy "
                    "(for example, resized to 4000 pixels on the long side)."
                )
            original.thumbnail((MAX_DIMENSION, MAX_DIMENSION))
            image = ImageOps.exif_transpose(original).convert("RGB")
    # OSError covers UnidentifiedImageError, Pillow's not-a-picture error.
    except (OSError, Image.DecompressionBombError) as exc:
        raise PhotoError("That file could not be read as a photo.") from exc

    # Only the pixels are kept. A new image built from them carries no
    # metadata at all: EXIF (camera, GPS), XMP, color profiles and JPEG
    # comments, which Pillow would otherwise copy into the saved file, are
    # all left behind.
    clean = Image.frombytes("RGB", image.size, image.tobytes())

    folder.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(16)}.jpg"
    clean.save(folder / name, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return name


def delete_photo(folder: Path, name: str | None) -> None:
    """Remove a stored photo if it exists."""
    if name:
        (folder / name).unlink(missing_ok=True)
