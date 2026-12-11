"""Maintenance commands.

    python -m m70serialnumbers.maintenance reset [--yes]

``reset`` deletes every registration and every stored photo, leaving the
schema in place. It is meant for clearing test data.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .config import ConfigError, Settings, load_settings
from .db import make_engine
from .models import Pistol
from .photos import NAME_PATTERN

CONFIRMATION = "YES"


@dataclass(frozen=True)
class ResetResult:
    """What a reset removed."""

    pistols: int
    photos: int


def reset_data(settings: Settings) -> ResetResult:
    """Delete every registration and every photo this app stored."""
    engine = make_engine(settings.database_url)
    try:
        with Session(engine) as session:
            pistols = session.scalar(select(func.count(Pistol.id))) or 0
            session.execute(delete(Pistol))
            session.commit()
    finally:
        engine.dispose()

    photos = 0
    pattern = re.compile(NAME_PATTERN)
    if settings.upload_path.is_dir():
        # Only files with the names this app generates; anything else in the
        # folder is left alone.
        for path in settings.upload_path.iterdir():
            if path.is_file() and pattern.match(path.name):
                path.unlink()
                photos += 1
    return ResetResult(pistols, photos)


def main(argv: list[str] | None = None) -> int:
    """Command-line entry point."""
    parser = argparse.ArgumentParser(prog="python -m m70serialnumbers.maintenance")
    commands = parser.add_subparsers(dest="command", required=True)
    reset = commands.add_parser("reset", help="delete all registrations and photos")
    reset.add_argument("--yes", action="store_true", help="do not ask to confirm")
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.command == "reset":
        if not args.yes:
            print(f"Database: {settings.database_path}")
            print(f"Photos:   {settings.upload_path}")
            answer = input(
                "This deletes EVERY registration and photo. "
                f"Type {CONFIRMATION} to continue: "
            )
            if answer.strip() != CONFIRMATION:
                print("Aborted; nothing was deleted.")
                return 1
        result = reset_data(settings)
        print(f"Deleted {result.pistols} registration(s) and {result.photos} photo(s).")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
