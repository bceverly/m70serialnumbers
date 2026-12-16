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

# =============================================================================
# m70serialnumbers
#
# Run `make` with no arguments for the list of targets.
# =============================================================================

SHELL       := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c

VENV        := .venv
VENV_PY     := $(VENV)/bin/python
PORT        ?= 5000
PID_FILE    := .server.pid
LOG_FILE    := server.log

export M70_CONFIG := $(CURDIR)/config.yaml

.DEFAULT_GOAL := help

.PHONY: help
help:
	@printf '\n  \033[1mm70serialnumbers\033[0m: Zastava M70 serial number registry\n'
	@printf '  \033[2mUsage: make <target>\033[0m\n'
	@awk 'BEGIN {FS = ":.*##"} \
		/^##@/ { printf "\n  \033[1;94m%s\033[0m\n", substr($$0, 5); next } \
		/^[a-zA-Z0-9_-]+:.*?##/ { printf "    \033[96m%-16s\033[0m %s\n", $$1, $$2 } \
	' $(MAKEFILE_LIST)
	@printf '\n  \033[2mFirst time? make install-dev && make start\033[0m\n\n'

##@ Setup

.PHONY: install-dev
install-dev: ## Create .venv and install dependencies, linters, scanners and git hooks
	@scripts/install-dev.sh

$(VENV_PY):
	@echo "No virtualenv found: run 'make install-dev' first." >&2
	@exit 1

config.yaml:
	@scripts/make-dev-config.sh

.PHONY: config
config: config.yaml ## Create a development config.yaml (email off, random secret) if absent

.PHONY: install-hooks
install-hooks: ## Install the pre-push hook (lint + security + test before every push)
	@scripts/install-hooks.sh

##@ Database

.PHONY: migrate
migrate: $(VENV_PY) config.yaml ## Create or upgrade the SQLite database (path from config.yaml)
	@$(VENV)/bin/alembic -c alembic.ini upgrade head

.PHONY: migration
migration: $(VENV_PY) config.yaml ## New migration from model changes: make migration m="what changed"
	@if [ -z "$(m)" ]; then echo 'Usage: make migration m="what changed"' >&2; exit 1; fi
	@$(VENV)/bin/alembic -c alembic.ini revision --autogenerate -m "$(m)"

.PHONY: database-reset
database-reset: $(VENV_PY) config.yaml ## Delete ALL registrations and photos (asks first; YES=1 skips the prompt)
	@$(VENV_PY) -m m70serialnumbers.maintenance reset $(if $(YES),--yes,)

##@ Run locally

.PHONY: start
start: migrate ## Run the site in the background at http://127.0.0.1:$(PORT) (log appends to server.log)
	@$(MAKE) --no-print-directory stop >/dev/null
	@printf '\n===== started %s =====\n' "$$(date '+%Y-%m-%d %H:%M:%S')" >> $(LOG_FILE)
	@nohup $(VENV)/bin/flask --app m70serialnumbers.wsgi run \
		--host 127.0.0.1 --port $(PORT) --reload >> $(LOG_FILE) 2>&1 & \
		echo $$! > $(PID_FILE)
	@for i in $$(seq 1 40); do \
		curl -sf "http://127.0.0.1:$(PORT)/healthz" >/dev/null 2>&1 && break; sleep 0.25; \
	done; \
	if curl -sf "http://127.0.0.1:$(PORT)/healthz" >/dev/null 2>&1; then \
		printf '\n  \033[1;92mRunning\033[0m at \033[1;96mhttp://127.0.0.1:%s\033[0m\n' "$(PORT)"; \
		printf '  \033[2mPID %s · log: %s (review links appear here) · stop: make stop\033[0m\n\n' \
			"$$(cat $(PID_FILE))" "$(LOG_FILE)"; \
	else \
		printf '\n  \033[1;91mThe site did not start.\033[0m Last lines of %s:\n\n' "$(LOG_FILE)"; \
		tail -20 $(LOG_FILE); exit 1; \
	fi

.PHONY: stop
stop: ## Stop the local site
	@if [ -f $(PID_FILE) ] && kill -0 "$$(cat $(PID_FILE))" 2>/dev/null; then \
		PID=$$(cat $(PID_FILE)); \
		pkill -TERM -P "$$PID" 2>/dev/null || true; \
		kill "$$PID" 2>/dev/null || true; \
		echo "Stopped (PID $$PID)."; \
	else \
		echo "Not running."; \
	fi; \
	rm -f $(PID_FILE)

.PHONY: logs
logs: ## Follow the local site's log
	@tail -f $(LOG_FILE)

##@ Quality

.PHONY: lint
lint: $(VENV_PY) ## black --check, pylint and shellcheck; any finding fails
	@scripts/lint.sh

.PHONY: lint-fix
lint-fix: $(VENV_PY) ## Reformat with black, then lint
	@scripts/lint.sh --fix

.PHONY: headers-check
headers-check: $(VENV_PY) ## Every source file must carry the copyright and BSD 3-Clause header
	@$(VENV_PY) scripts/license_headers.py

.PHONY: headers-fix
headers-fix: $(VENV_PY) ## Add the copyright and BSD 3-Clause header where it is missing
	@$(VENV_PY) scripts/license_headers.py --fix

.PHONY: test
test: $(VENV_PY) ## Unit tests; fails under 80% line coverage or on any skip or warning
	@$(VENV)/bin/pytest

.PHONY: parts-diagram
parts-diagram: $(VENV_PY) ## Re-render static/m70-parts-diagram.jpg from the parts drawing
	@scripts/render-parts-diagram.sh

.PHONY: coverage-badge
coverage-badge: $(VENV_PY) ## Rewrite docs/images/coverage.svg from the last make test
	@$(VENV_PY) scripts/coverage_badge.py

.PHONY: security
security: $(VENV_PY) ## semgrep, bandit, pip-audit, Snyk, gitleaks; any finding or missing tool fails
	@scripts/security.sh

.PHONY: check
check: headers-check lint security test ## headers + lint + security + test (what the pre-push hook runs)

##@ Release and packaging

.PHONY: release
release: ## Check, bump the version, tag v1.2.3.4 and push (make release VERSION=1.2.3.4)
	@scripts/release.sh

.PHONY: force-release
force-release: ## make release without local checks or the pre-push hook; CI checks on GitHub (VERSION=1.2.3.4)
	@M70_FORCE_RELEASE=1 scripts/release.sh

.PHONY: vendor
vendor: ## Download runtime dependencies as wheels for the offline Launchpad build
	@scripts/vendor-wheels.sh

.PHONY: deb
deb: vendor ## Build the binary .deb (needs Ubuntu 26.04)
	@scripts/build-deb.sh

.PHONY: deb-source
deb-source: vendor ## Build the signed source package for the PPA
	@scripts/build-deb.sh --source

.PHONY: deb-test
deb-test: ## Install the built .deb in a clean Ubuntu 26.04 container and check it
	@scripts/test-installer.sh

.PHONY: deb-clean
deb-clean: ## Remove packaging output
	@rm -rf debian/m70serialnumbers debian/.debhelper debian/files debian/changelog \
		debian/control debian/*.substvars debian/*.debhelper.log debian/*.debhelper \
		debian/debhelper-build-stamp debian/m70serialnumbers.service vendor
	@rm -f ../m70serialnumbers_*.{deb,changes,buildinfo,dsc,tar.xz,build} 2>/dev/null || true

##@ Housekeeping

.PHONY: clean
clean: stop ## Remove caches and build output (keeps .venv, config.yaml, the database)
	@rm -rf .pytest_cache .coverage coverage.xml htmlcov .security-reports
	@find . -type d -name __pycache__ -not -path './.venv*' -prune -exec rm -rf {} +
	@rm -f $(LOG_FILE)
