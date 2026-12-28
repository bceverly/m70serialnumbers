# Release pipeline setup: Launchpad, GitHub, SonarQube Cloud, Dependabot

`make release` pushes a `v1.2.3.4` tag. The Release workflow then waits for
CI and Security to pass on that commit, builds the package on Ubuntu 26.04,
test-installs it, uploads it to the Launchpad PPA, creates the GitHub
release and runs the SonarQube Cloud analysis. This is what has to exist for
that to work.

## Launchpad

You already have a Launchpad account (`~bceverly`), a signed Ubuntu Code of
Conduct and an OpenPGP key registered for the milsurp PPA. That same key can
sign this package.

1. **Create the PPA**: <https://launchpad.net/~bceverly/+activate-ppa>
   - URL: `m70serialnumbers`
   - Display name: `m70serialnumbers`
   - Description: "Zastava M70 serial number registry web site"
2. On the new PPA's page, **Change details** → under *Processors* keep
   `amd64`. (Series are chosen by the upload: the package targets
   `resolute`, Ubuntu 26.04.)
3. Make sure the signing key's user ID (name and email) is the identity you
   will put in the `DEBFULLNAME` / `DEBEMAIL` variables below, and that the
   key is listed at <https://launchpad.net/~bceverly/+editpgpkeys>.

If you want a separate key for this project instead:

```sh
gpg --full-generate-key            # RSA 4096, name/email for package signing
gpg --armor --export <FPR>         # paste into launchpad.net/~bceverly/+editpgpkeys
gpg --keyserver keyserver.ubuntu.com --send-keys <FPR>
```

Launchpad emails a confirmation that must be decrypted and followed.

## GitHub repository settings

**Settings → Secrets and variables → Actions → Secrets**

| Secret | Value |
|---|---|
| `LAUNCHPAD_GPG_PRIVATE_KEY` | `gpg --armor --export-secret-keys <FPR>` (the whole block) |
| `LAUNCHPAD_GPG_PASSPHRASE` | that key's passphrase |
| `SONAR_TOKEN` | SonarQube Cloud token (below) |
| `SNYK_TOKEN` | Snyk API token: <https://app.snyk.io/account> |

**Settings → Secrets and variables → Dependabot**: add `SNYK_TOKEN` here as
well. GitHub does not give Actions secrets to runs started by Dependabot, so
without it `make security` fails on every Dependabot pull request.

**Settings → Secrets and variables → Actions → Variables**

| Variable | Value |
|---|---|
| `DEBFULLNAME` | optional; name on the signing key (default: read from the key) |
| `DEBEMAIL` | optional; email on the signing key (default: read from the key) |
| `LAUNCHPAD_PPA` | optional; defaults to `ppa:bceverly/m70serialnumbers` |

**Settings → Environments → New environment**: `launchpad`. Leave it open
for fully automatic uploads, or add yourself as a required reviewer to
approve each PPA upload by hand.

**Settings → Code security**: turn on *Dependency graph*, *Dependabot
alerts*, *Dependabot security updates* and *CodeQL* (the workflow runs it;
GitHub needs code scanning enabled to show the results).

**Settings → Rules → Rulesets → New ruleset → New branch ruleset**, to
protect `main`:

- Name `protect-main`, Enforcement status **Active**.
- **Bypass list → Add bypass → Repository admin**, set to *Always allow*.
  `make release` pushes its version-bump commit straight to `main`; without
  this bypass the rules below would reject it.
- **Target branches → Add target → Include default branch**.
- Rules:
  - **Restrict deletions**
  - **Block force pushes**
  - **Require a pull request before merging**, required approvals `0` (a
    solo project cannot approve its own PRs; this still forces Dependabot's
    and anyone else's changes through a PR)
  - **Require status checks to pass**: add `Lint`, `Unit tests`,
    `Migrations`, `make security` and `CodeQL`. A check only appears in the
    picker after it has run once, so push first.

Optionally a second ruleset, **New tag ruleset** `protect-release-tags`,
targeting `v*`, with **Restrict updates** and **Restrict deletions** (same
Repository admin bypass), so a published release tag cannot be moved.

The GitHub token the workflows use is built in; nothing to create for it.

## SonarQube Cloud

1. <https://sonarcloud.io> → **+ → Analyze new project** → organization
   `bceverly` → pick `m70serialnumbers`. The project key must be
   `bceverly_m70serialnumbers` (as in `sonar-project.properties`).
2. **Administration → Analysis Method**: turn **Automatic Analysis off**.
   The analysis runs from the Release workflow instead, with coverage.
3. **My Account → Security → Generate Tokens**: create a token and store
   it as the `SONAR_TOKEN` secret.
4. Optionally set the new-code definition to *Previous version*, so each
   release is compared with the one before it.

## Snyk

`make security` requires Snyk locally as well as in CI:

```sh
curl -sSfL https://static.snyk.io/cli/latest/snyk-linux -o snyk
sudo install -m 0755 snyk /usr/local/bin/snyk && rm snyk
snyk auth
```

## Checking it end to end

```sh
make release          # answer y
```

Then watch **Actions → Release**. When `publish` finishes, the upload shows
at <https://launchpad.net/~bceverly/+archive/ubuntu/m70serialnumbers/+packages>
(Launchpad builds asynchronously, usually within 15 minutes; rejections are
emailed to the signing key's address).
