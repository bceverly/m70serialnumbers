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

from PIL import Image, ImageOps, UnidentifiedImageError

ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
MAX_DIMENSION = 2000
MAX_PIXELS = 50_000_000
JPEG_QUALITY = 85
NAME_PATTERN = r"^[0-9a-f]{32}\.jpg$"

Image.MAX_IMAGE_PIXELS = MAX_PIXELS


class PhotoError(ValueError):
    """The upload could not be read as an image."""


def save_photo(stream: BinaryIO, folder: Path) -> str:
    """Re-encode the uploaded image into folder; return the new file name."""
    try:
        with Image.open(stream, formats=ALLOWED_FORMATS) as original:
            original.load()
            image = ImageOps.exif_transpose(original).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise PhotoError("That file could not be read as a photo.") from exc

    image.thumbnail((MAX_DIMENSION, MAX_DIMENSION))
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{secrets.token_hex(16)}.jpg"
    image.save(folder / name, "JPEG", quality=JPEG_QUALITY, optimize=True)
    return name


def delete_photo(folder: Path, name: str | None) -> None:
    """Remove a stored photo if it exists."""
    if name:
        (folder / name).unlink(missing_ok=True)
