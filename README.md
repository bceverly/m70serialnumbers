# m70serialnumbers

[![CI](https://github.com/bceverly/m70serialnumbers/actions/workflows/ci.yml/badge.svg)](https://github.com/bceverly/m70serialnumbers/actions/workflows/ci.yml)
[![Security](https://github.com/bceverly/m70serialnumbers/actions/workflows/security.yml/badge.svg)](https://github.com/bceverly/m70serialnumbers/actions/workflows/security.yml)
[![Release](https://github.com/bceverly/m70serialnumbers/actions/workflows/release.yml/badge.svg)](https://github.com/bceverly/m70serialnumbers/actions/workflows/release.yml)
[![Coverage](docs/images/coverage.svg)](#quality-gates)
[![Quality Gate](https://sonarcloud.io/api/project_badges/measure?project=bceverly_m70serialnumbers&metric=alert_status)](https://sonarcloud.io/summary/new_code?id=bceverly_m70serialnumbers)
[![Bugs](https://sonarcloud.io/api/project_badges/measure?project=bceverly_m70serialnumbers&metric=bugs)](https://sonarcloud.io/summary/new_code?id=bceverly_m70serialnumbers)
[![Vulnerabilities](https://sonarcloud.io/api/project_badges/measure?project=bceverly_m70serialnumbers&metric=vulnerabilities)](https://sonarcloud.io/summary/new_code?id=bceverly_m70serialnumbers)
[![Code Smells](https://sonarcloud.io/api/project_badges/measure?project=bceverly_m70serialnumbers&metric=code_smells)](https://sonarcloud.io/summary/new_code?id=bceverly_m70serialnumbers)
<br>
[![License: BSD 3-Clause](https://img.shields.io/badge/license-BSD--3--Clause-blue.svg)](LICENSE)
[![Python 3.14](https://img.shields.io/badge/python-3.14-blue.svg)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/flask-3.1-blue.svg)](https://flask.palletsprojects.com/)
[![Ubuntu 26.04](https://img.shields.io/badge/ubuntu-26.04%20LTS-E95420.svg)](https://ubuntu.com/)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)
[![pylint](https://img.shields.io/badge/pylint-0%20messages-brightgreen.svg)](https://github.com/pylint-dev/pylint)
[![Security: semgrep · bandit · pip-audit · snyk · gitleaks](https://img.shields.io/badge/security-semgrep%20%C2%B7%20bandit%20%C2%B7%20pip--audit%20%C2%B7%20snyk%20%C2%B7%20gitleaks-brightgreen.svg)](#quality-gates)

```text
  ____________________________________
 |____________________________|||||||||\_
 |  ZASTAVA M70  7.65mm  o    |||||||||  |
 |____________________________|||||||||__|
        |___    _____________________   |
            \  /  _)    |:::::::::::::| |
             \/__/      |:::::::::::::| |
                        |:::::::::::::| |
                        |:::::::::::::|_|
                        |_____________|
```

Serial number registry for Zastava(TM) M70 military surplus pistols in
.32 ACP. Owners register what they know about their pistols, anonymously,
so the community can work out when and in what order they were made.

Live site: <https://m70serialnumbers.com>

## What the site does

- **Register a pistol** without an account (with a self-hosted image
  captcha: no third-party service, no JavaScript). Only a *partial* serial is
  kept: the letter prefix (if any), the first three digits and the total
  number of digits, plus the caliber (7.65mm or 9mm Kratak). Optional: the date code from the bottom of the magazine
  well, the production year, notes, and photos of the left and right sides.
- **Review before publishing.** Each registration emails the administrator
  a private link to approve or delete it. Nothing appears until approved.
- **Date your pistol.** Enter a letter prefix and the first three digits to
  get an estimated year, or a range of years where that is all the serial can
  tell. The model (`dating.py`) is fitted to the dated pistols in the database
  on every request. The same estimates fill in missing years in the listings,
  marked "(est.)"; they are never stored.
- **Search.** See where a partial serial falls among the pistols on record: it
  is shown as a red row in the listing, on its page.
- **Information.** What the recorded pistols show about dates, prefixes, date
  codes and electropencil numbers, with charts drawn from the database.
- **Where to look.** A labeled photo shows the stamped serial numbers and
  date code, and a labeled drawing of the field-stripped parts shows where
  each electropencil number is (frame, slide, barrel, hammer group). The
  drawing also appears next to the markings on the registration form, and
  as a picture under the home page photo (`make parts-diagram` re-renders
  that picture after the drawing changes).
- **Browse by year.** The home page shows the total count and every
  production year on record; each year opens a paged table.

Photos are re-encoded on upload, which strips all metadata (including GPS
location). nginx's access log leaves out client IP addresses.

## Running it locally

Ubuntu 26.04 (Python 3.14):

```sh
make install-dev   # system packages, .venv, scanners, config.yaml, database, git hooks
make start         # http://127.0.0.1:5000 (Flask's built-in server, auto-reload)
make logs          # follow server.log; review links are printed here
make stop
```

The development `config.yaml` has email turned off, so the review link for
each registration is written to `server.log` instead of being emailed.

## Make targets

| Target | What it does |
|---|---|
| `make start` / `make stop` / `make logs` | Run the site locally (`server.log` is appended to, never cleared) |
| `make migrate` | Create or upgrade the SQLite database (Alembic); path from `config.yaml` |
| `make migration m="..."` | Generate a new migration from model changes |
| `make database-reset` | Delete every registration and photo (keeps the schema); asks you to type YES, or `YES=1` to skip |
| `make headers-check` / `make headers-fix` | Every source file must start with the copyright and BSD 3-Clause header / add it where missing |
| `make lint` | black, pylint, shellcheck; **any** message fails |
| `make test` | pytest; fails under 80% line coverage, on any warning, and on any skipped test |
| `make parts-diagram` | Re-render `static/m70-parts-diagram.jpg` (home page picture) from the parts drawing; needs Chrome or Chromium |
| `make coverage-badge` | Rewrite `docs/images/coverage.svg` from the last test run (`make release` does this for you) |
| `make security` | semgrep, bandit, pip-audit, Snyk, gitleaks; any finding or missing tool fails |
| `make release [VERSION=1.2.3.4]` | lint + security + test, confirm (y/N), bump, commit, tag `v1.2.3.4`, push |
| `make force-release [VERSION=1.2.3.4]` | Same, but no local checks and no pre-push hook; GitHub CI still gates publishing |
| `make deb` / `make deb-test` | Build the .deb / install it in a clean 26.04 container and check it |

Versions have four numbers. `make release` with no `VERSION` adds one to the
last number of the highest tag (the first release is `v1.0.0.0`). A `v` in
`VERSION` is accepted and ignored.

## Quality gates

- **pre-push hook** (installed by `make install-dev` or `make install-hooks`):
  runs `make headers-check`, `make lint`, `make security` and `make test`
  before every push.
- **GitHub Actions**: `CI` (license headers, lint, tests, migrations) and `Security` (make
  security, CodeQL; also weekly) on every push and pull request.
- **Release workflow** on each `v*` tag: waits for CI and Security to pass on
  the tagged commit, builds the .deb on Ubuntu 26.04, installs it in a clean
  container, uploads it to the Launchpad PPA, creates the GitHub release and
  runs the SonarQube Cloud analysis.
- **Dependabot** proposes dependency and GitHub Actions updates weekly as
  pull requests for review.

Security exceptions are dated and expire (`.snyk` for Snyk,
`PIP_AUDIT_EXCEPTIONS` in `scripts/security.sh` for pip-audit), so they cannot be
forgotten.

## Production

The site runs on a DigitalOcean droplet (Frankfurt) with Ubuntu 26.04 from
the PPA `ppa:bceverly/m70serialnumbers`: gunicorn on 127.0.0.1:8070 behind
nginx, HTTPS only, with a Let's Encrypt certificate issued through
DigitalOcean DNS. See:

- [docs/deployment.md](docs/deployment.md): server setup, certificate, nginx
- [docs/release-setup.md](docs/release-setup.md): Launchpad, GitHub secrets,
  SonarQube Cloud, Dependabot
- [docs/dns-setup.md](docs/dns-setup.md): Hover to DigitalOcean DNS
- [ROADMAP.md](ROADMAP.md): progress and plans

## License

Copyright (c) 2026 Bryan C. Everly. BSD 3-Clause; see [LICENSE](LICENSE).
Every source file carries the copyright and license in a comment block at
the top, and every page shows the version, copyright and license.

The home page photo is
[“Pištola M70 desna”](https://commons.wikimedia.org/wiki/File:Pi%C5%A1tola_M70_desna.JPG)
by Rizik123, licensed
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/), resized. The labeled
version of it on the where-to-look page is shared under the same license.

Zastava is a trademark of its owner. This project is not affiliated with or
endorsed by Zastava Arms.
