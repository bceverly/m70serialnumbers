# Roadmap

Status key: `[x]` done, `[ ]` not started, `[~]` in progress.

## Phase 1: Infrastructure

- [x] Create GitHub repository with BSD 3-Clause license
- [x] Register `m70serialnumbers.com` at Hover
- [~] Delegate DNS from Hover to DigitalOcean ([docs/dns-setup.md](docs/dns-setup.md))
  - [x] Add the domain in DigitalOcean
  - [x] DNSSEC confirmed off (unsigned)
  - [~] Nameservers changed at Hover (registry still showed Hover on 2026-12-11)
  - [~] CAA record `0 issue "letsencrypt.org"` (DigitalOcean still served `letsencrypt.com` on 2026-12-11)
- [ ] Create droplet (smallest size, Frankfurt `fra1`, Ubuntu 26.04)
- [ ] Add `A` / `AAAA` / `www` records pointing at the droplet
- [ ] Droplet hardening (non-root user, SSH keys only, ufw, unattended upgrades, swap)
- [ ] DigitalOcean API token (domain scopes only) for certbot
- [ ] Issue the certificate with `certbot-dns-digitalocean`; confirm `certbot renew --dry-run`
- [ ] Ask DigitalOcean to unblock outbound SMTP if Gmail delivery times out

## Phase 2: Application (first version built 2026-12-11)

- [x] Flask app, SQLite, Alembic migrations (`make migrate`), YAML settings
- [x] Home page: purpose, anonymity, approval notice, photo with CC BY-SA credit
- [x] Registration: letter prefix, first three digits, digit count, date
      code, production year, notes, left/right photos
- [x] Photos re-encoded on upload (metadata and GPS stripped; JPEG/PNG/WebP only)
- [x] Review email with a private approve/delete link; nothing public until approved
- [x] Closest-example search by letter and first three digits
- [x] Total count, list of years, paged table per year, pistol detail page
- [x] Input hardening: validation, invisible-character stripping, CSRF,
      CSP, bound SQL parameters, honeypot, nginx rate limit on /register
- [x] `make start` / `make stop` for local testing (Flask's built-in server)
- [x] `make database-reset` to clear test data (registrations and photos)
- [x] Self-hosted image captcha on registration (single use, 30-minute expiry,
      no third party, no JavaScript); nginx rate limit on captcha images
- [x] Where-to-look page: labeled photo of the stamped serials and a labeled
      drawing of the stripped parts with each electropencil number (2026-12-16)
- [x] Date-your-pistol page, estimated years in the listings, and an
      information page with charts, all worked out from the database (2026-12-28)
- [x] Debian package runs the database migrations on every install and upgrade
      (installer test proves an upgrade brings an older schema forward)

## Phase 3: Quality, release and packaging (built 2026-12-11)

- [x] `make lint` (black, pylint, shellcheck; any message fails)
- [x] `make test` (pytest; 80% coverage gate; warnings and skips fail)
- [x] `make security` (semgrep, bandit, pip-audit, Snyk, gitleaks; missing tool fails)
- [x] pre-push hook running lint, security and test
- [x] `make release` / `make force-release` with four-part `v1.2.3.4` tags
- [x] GitHub Actions: CI, Security (+ CodeQL, weekly), Release
- [x] Debian package with vendored wheels, nginx config with a separate TLS snippet
- [x] Dependabot for pip and GitHub Actions
- [x] SonarQube Cloud analysis on each release
- [x] Copyright and BSD 3-Clause header on every source file, audited by
      `make headers-check` (pre-push hook, `make release`, CI); version,
      copyright and license in every page footer
- [x] Coverage badge generated locally and committed by `make release`
- [ ] Create the Launchpad PPA and the GitHub secrets/variables ([docs/release-setup.md](docs/release-setup.md))
- [ ] Create the SonarQube Cloud project, turn off Automatic Analysis
- [~] First release: v1.0.0.1's package build failed (DEBFULLNAME/DEBEMAIL
      were empty); the workflow now reads them from the signing key
- [ ] A successful PPA build
- [ ] Revisit the `.snyk` and pip-audit exceptions (Pillow, gunicorn) before 2027-01-31

## Phase 4: Operations

- [ ] Install from the PPA on the droplet and go live
- [ ] Offsite backup of `/var/lib/m70serialnumbers`
- [ ] Uptime monitoring of `/healthz`

## Ideas

- CSV export of approved data for researchers
- Admin page listing pending registrations (in addition to the email links)
