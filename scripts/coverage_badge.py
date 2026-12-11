#!/usr/bin/env python3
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
#
"""Write docs/images/coverage.svg from the last test run's line coverage.

    make coverage-badge

`make release` runs this after the tests and commits the badge with the
version bump, so the README shows the coverage of the latest release
without depending on any outside service.
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

import coverage

ROOT = Path(__file__).resolve().parent.parent
BADGE = ROOT / "docs" / "images" / "coverage.svg"
COLORS = ((90, "#4c1"), (80, "#97ca00"), (70, "#a4a61d"), (60, "#dfb317"))
TEMPLATE = """<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="20" \
role="img" aria-label="coverage: {value}">
  <title>coverage: {value}</title>
  <linearGradient id="s" x2="0" y2="100%">
    <stop offset="0" stop-color="#bbb" stop-opacity=".1"/>
    <stop offset="1" stop-opacity=".1"/>
  </linearGradient>
  <clipPath id="r"><rect width="{total}" height="20" rx="3" fill="#fff"/></clipPath>
  <g clip-path="url(#r)">
    <rect width="{left}" height="20" fill="#555"/>
    <rect x="{left}" width="{right}" height="20" fill="{color}"/>
    <rect width="{total}" height="20" fill="url(#s)"/>
  </g>
  <g fill="#fff" text-anchor="middle" font-family="Verdana,Geneva,DejaVu Sans,sans-serif" \
font-size="11">
    <text x="{label_x}" y="14">coverage</text>
    <text x="{value_x}" y="14">{value}</text>
  </g>
</svg>
"""


def color_for(percent: float) -> str:
    """Shields-style color for a coverage percentage."""
    for floor, color in COLORS:
        if percent >= floor:
            return color
    return "#e05d44"


def render(percent: float) -> str:
    """The badge as SVG text."""
    value = f"{percent:.1f}%"
    left, right = 61, 7 * len(value) + 10
    return TEMPLATE.format(
        total=left + right,
        left=left,
        right=right,
        color=color_for(percent),
        value=value,
        label_x=left / 2,
        value_x=left + right / 2,
    )


def main() -> int:
    """Read .coverage and write the badge."""
    data = coverage.Coverage(config_file=str(ROOT / "pyproject.toml"))
    try:
        data.load()
        percent = data.report(file=io.StringIO())
    except coverage.CoverageException as exc:
        print(f"No coverage data ({exc}); run make test first.", file=sys.stderr)
        return 1
    BADGE.parent.mkdir(parents=True, exist_ok=True)
    BADGE.write_text(render(percent), encoding="utf-8")
    print(f"{BADGE.relative_to(ROOT)}: {percent:.1f}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
