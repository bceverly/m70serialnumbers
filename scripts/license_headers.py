#!/usr/bin/env python3
"""Check, or add, the copyright and BSD 3-Clause header on every source file.

    make headers-check     fail if any file is missing the header
    make headers-fix       add the header where it is missing

Every file in the repository is either checked or explicitly exempt
(documentation, images, the license files themselves, and local or generated
files that are never committed). A file of a type this script does not know
fails the check, so a new kind of file cannot slip through unnoticed: give it
a comment style below, or exempt it.
"""

from __future__ import annotations

import argparse
import fnmatch
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

HEADER = """\
Copyright (c) 2026 Bryan C. Everly
All rights reserved.
SPDX-License-Identifier: BSD-3-Clause

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.

2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

3. Neither the name of the copyright holder nor the names of its
   contributors may be used to endorse or promote products derived from
   this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE."""

# Directories never looked into: tooling, caches, build output, local data.
SKIP_DIRS = {
    ".git",
    ".venv",
    ".venv-semgrep",
    "vendor",
    "__pycache__",
    ".pytest_cache",
    ".security-reports",
    "photos",
    "debian/m70serialnumbers",
    "debian/.debhelper",
}

# Files that are not source: documentation, images, the license texts, and
# local or generated files that .gitignore keeps out of the repository.
EXEMPT = [
    "LICENSE",
    "*.md",
    "*.jpg",
    "*.png",
    "*.svg",
    "debian/copyright",
    "debian/source/format",
    "config.yaml",
    "m70.db*",
    "server.log",
    ".server.pid",
    ".coverage",
    "coverage.xml",
    "debian/control",
    "debian/changelog",
    "debian/files",
    "debian/*.substvars",
    "debian/*.debhelper*",
    "debian/debhelper-build-stamp",
    "debian/m70serialnumbers.service",
]

HASH_SUFFIXES = {
    ".py", ".sh", ".yml", ".yaml", ".toml", ".ini", ".conf", ".service",
    ".properties", ".txt", ".env", ".mako", ".sample", ".in",
}  # fmt: skip
HASH_NAMES = {
    "Makefile",
    ".gitignore",
    ".pylintrc",
    ".snyk",
    "debian/rules",
    "debian/postinst",
    "debian/postrm",
    "debian/source/options",
    ".githooks/pre-push",
    "deploy/logrotate/m70serialnumbers",
}

# Lines are compared with their comment markers removed.
MARKERS = re.compile(r"^\s*(?:\{#-?|-?#\}|/\*|\*/|\*|#)?\s?")
SCAN_LINES = 60


@dataclass(frozen=True)
class Style:
    """How to write a comment block in one kind of file."""

    name: str

    def render(self) -> str:
        """The header as a comment block in this style, ending in a newline."""
        lines = HEADER.splitlines()
        if self.name == "hash":
            body = [f"# {line}" if line else "#" for line in lines]
        elif self.name == "css":
            body = ["/*", *(f" * {line}" if line else " *" for line in lines), " */"]
        else:  # jinja: stripped from the rendered page
            body = ["{#-", *lines, "-#}"]
        return "\n".join(body) + "\n"


HASH, CSS, JINJA = Style("hash"), Style("css"), Style("jinja")


def relative(path: Path) -> str:
    """Repository-relative path with forward slashes."""
    return path.relative_to(ROOT).as_posix()


def style_for(rel: str) -> Style | None:
    """Comment style for a file, or None if the type is unknown."""
    name = Path(rel).name
    suffix = Path(rel).suffix
    if rel in HASH_NAMES or name in HASH_NAMES or suffix in HASH_SUFFIXES:
        return HASH
    if suffix == ".css":
        return CSS
    if suffix == ".html":
        return JINJA
    return None


def is_exempt(rel: str) -> bool:
    """Whether a file is deliberately not checked."""
    return any(fnmatch.fnmatch(rel, pattern) for pattern in EXEMPT)


def repository_files() -> list[str]:
    """Every file under the root, skipping the directories in SKIP_DIRS."""
    found = []
    stack = [ROOT]
    while stack:
        folder = stack.pop()
        for entry in folder.iterdir():
            rel = relative(entry)
            if entry.is_dir():
                if entry.name not in SKIP_DIRS and rel not in SKIP_DIRS:
                    stack.append(entry)
            elif entry.is_file():
                found.append(rel)
    return sorted(found)


def normalize(text: str) -> str:
    """Words only: comment markers and line breaks removed."""
    stripped = (MARKERS.sub("", line) for line in text.splitlines())
    return " ".join(" ".join(stripped).split())


EXPECTED = normalize(HEADER)


def has_header(text: str) -> bool:
    """Whether the header appears near the top of the text."""
    return EXPECTED in normalize("\n".join(text.splitlines()[:SCAN_LINES]))


def add_header(text: str, style: Style) -> str:
    """The text with the header inserted after any shebang line."""
    block = style.render()
    if text.startswith("#!"):
        first, _, rest = text.partition("\n")
        return f"{first}\n{block}{'#' if style is HASH else ''}\n{rest}"
    return f"{block}\n{text}"


def main(argv: list[str] | None = None) -> int:
    """Check every file; with --fix, add missing headers."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fix", action="store_true", help="add missing headers")
    args = parser.parse_args(argv)

    missing, unknown, checked = [], [], 0
    for rel in repository_files():
        if is_exempt(rel):
            continue
        style = style_for(rel)
        if style is None:
            unknown.append(rel)
            continue
        checked += 1
        path = ROOT / rel
        text = path.read_text(encoding="utf-8")
        if has_header(text):
            continue
        if args.fix:
            path.write_text(add_header(text, style), encoding="utf-8")
            print(f"  added header: {rel}")
        else:
            missing.append(rel)

    for rel in unknown:
        print(f"  unknown file type (add a style or exempt it): {rel}")
    for rel in missing:
        print(f"  missing copyright/license header: {rel}")
    if missing or unknown:
        print(f"License headers: {len(missing) + len(unknown)} problem(s).")
        if missing:
            print("Run `make headers-fix` to add the header.")
        return 1
    print(f"License headers: all {checked} source files carry the header.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
