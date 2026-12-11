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
