#!/usr/bin/env bash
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
# Render the parts drawing (templates/_parts_diagram.html) to
# m70serialnumbers/static/m70-parts-diagram.jpg, the 1200x900 picture under
# the pistol photo on the home page. Run it after changing the drawing:
#
#   make parts-diagram
#
# Needs google-chrome (or chromium) for the headless render and the
# project's .venv for Pillow.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1
PARTIAL=m70serialnumbers/templates/_parts_diagram.html
CSS="$PWD/m70serialnumbers/static/style.css"
OUT=m70serialnumbers/static/m70-parts-diagram.jpg

CHROME=""
for candidate in google-chrome chromium chromium-browser; do
  if command -v "$candidate" >/dev/null 2>&1; then
    CHROME="$candidate"
    break
  fi
done
if [ -z "$CHROME" ]; then
  echo "render-parts-diagram: google-chrome or chromium is required" >&2
  exit 1
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# The partial is plain markup apart from Jinja comments; drop those and
# frame the drawing on a 1200x900 page in the site's colors and type.
.venv/bin/python -I - "$PARTIAL" "$CSS" "$WORK/page.html" <<'PY'
import re
import sys
from pathlib import Path

partial, css, out = sys.argv[1:4]
body = re.sub(r"\{#.*?#\}", "", Path(partial).read_text(encoding="utf-8"), flags=re.S)
Path(out).write_text(
    f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<link rel="stylesheet" href="file://{css}">
<style>
  html, body {{ margin: 0; width: 1200px; height: 900px; overflow: hidden; }}
  body {{ display: flex; align-items: center; justify-content: center; }}
  .diagram {{ margin: 0; }}
  .diagram svg {{ width: auto; height: 880px; }}
  .diagram figcaption {{ display: none; }}
</style></head>
<body>{body}</body></html>
""",
    encoding="utf-8",
)
PY

"$CHROME" --headless=new --disable-gpu --no-sandbox --hide-scrollbars \
  --allow-file-access-from-files --window-size=1200,900 \
  --screenshot="$WORK/page.png" "file://$WORK/page.html" >/dev/null 2>&1

.venv/bin/python -I - "$WORK/page.png" "$OUT" <<'PY'
import sys
from PIL import Image

src, out = sys.argv[1:3]
Image.open(src).convert("RGB").resize((1200, 900)).save(out, "JPEG", quality=85, optimize=True)
PY
echo "Wrote $OUT"
