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
# Install the built .deb into a clean Ubuntu 26.04 container and check that
# the service account, settings, database and web app all work.
#
#   make deb && make deb-test
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEB="$(find "$ROOT/.." -maxdepth 1 -name 'm70serialnumbers_*_amd64.deb' | sort -V | tail -1)"
[ -n "$DEB" ] || { echo "No .deb found next to the checkout; run make deb" >&2; exit 1; }
command -v docker >/dev/null || { echo "docker is required" >&2; exit 1; }
echo "Testing $(basename "$DEB")"

docker run --rm -v "$DEB:/tmp/pkg.deb:ro" ubuntu:26.04 bash -euc '
  export DEBIAN_FRONTEND=noninteractive
  check() { local what="$1"; shift; if "$@"; then echo "  ok      $what"; else echo "  FAILED  $what"; exit 1; fi; }
  apt-get update -qq
  apt-get install -y -qq /tmp/pkg.deb curl openssl >/dev/null
  CONF=/etc/m70serialnumbers/config.yaml
  check "service account"    getent passwd m70serialnumbers
  check "config is mode 640" test "$(stat -c %a $CONF)" = 640
  check "secret generated"   bash -c "! grep -q CHANGE-ME-CHANGE-ME $CONF"
  check "database migrated"  test -f /var/lib/m70serialnumbers/m70.db
  at_head() {
    cd /opt/m70serialnumbers && runuser -u m70serialnumbers -- env M70_CONFIG=$CONF \
      .venv/bin/alembic -c alembic.ini current 2>/dev/null | grep -q "(head)"
  }
  check "database at the latest migration" at_head
  check "tls snippet"        test -f /etc/nginx/snippets/m70serialnumbers-ssl.conf
  check "nginx site"         test -f /etc/nginx/sites-available/m70serialnumbers
  check "error log folder"   test -d /var/log/m70serialnumbers
  check "logrotate accepts its config" logrotate -d /etc/logrotate.d/m70serialnumbers
  cd /opt/m70serialnumbers
  runuser -u m70serialnumbers -- env M70_CONFIG=$CONF \
    .venv/bin/gunicorn --bind 127.0.0.1:8070 --workers 1 --daemon m70serialnumbers.wsgi:app
  for _ in $(seq 1 40); do curl -sf http://127.0.0.1:8070/healthz >/dev/null && break; sleep 0.25; done
  check "healthz answers"    test "$(curl -sf http://127.0.0.1:8070/healthz)" = ok
  check "home page renders"  bash -c "curl -sf http://127.0.0.1:8070/ | grep -q \"reviewed before it appears\""
  echo "# local edit that an upgrade must keep" >> /etc/nginx/snippets/m70serialnumbers-ssl.conf
  SUM=$(sha256sum $CONF /etc/nginx/snippets/m70serialnumbers-ssl.conf)
  apt-get install -y -qq --reinstall /tmp/pkg.deb >/dev/null
  check "reinstall keeps config and TLS snippet" \
    test "$SUM" = "$(sha256sum $CONF /etc/nginx/snippets/m70serialnumbers-ssl.conf)"
  # An upgrade from a database one migration behind must bring it forward.
  (cd /opt/m70serialnumbers && runuser -u m70serialnumbers -- env M70_CONFIG=$CONF \
    .venv/bin/alembic -c alembic.ini downgrade -1 >/dev/null 2>&1)
  check "database is behind before the upgrade" bash -c "! (cd /opt/m70serialnumbers && runuser -u m70serialnumbers -- env M70_CONFIG=$CONF .venv/bin/alembic -c alembic.ini current 2>/dev/null | grep -q head)"
  apt-get install -y -qq --reinstall /tmp/pkg.deb >/dev/null
  check "upgrade migrated the database" at_head
  LE=/etc/letsencrypt/live/m70serialnumbers.com
  mkdir -p "$LE"
  openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=m70serialnumbers.com \
    -keyout "$LE/privkey.pem" -out "$LE/fullchain.pem" 2>/dev/null
  ln -sf /etc/nginx/sites-available/m70serialnumbers /etc/nginx/sites-enabled/
  rm -f /etc/nginx/sites-enabled/default
  check "nginx accepts the site" nginx -t -q
  nginx
  check "http redirects to https" bash -c "curl -s -o /dev/null -w %{http_code}:%{redirect_url} -H \"Host: m70serialnumbers.com\" http://127.0.0.1/x | grep -q \"^301:https://m70serialnumbers.com/x\""
  check "https proxies to the app" bash -c "curl -sk --resolve m70serialnumbers.com:443:127.0.0.1 https://m70serialnumbers.com/healthz | grep -qx ok"
  echo "ALL CHECKS PASSED"
'
