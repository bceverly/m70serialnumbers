#!/usr/bin/env bash
#
# Create config.yaml for local development from config.yaml.sample:
# a random secret key, email turned off (review links go to the log), the
# database and photos in the repository directory. Mode 600, gitignored.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ -f config.yaml ]; then
  echo "config.yaml already exists; leaving it alone."
  exit 0
fi

SECRET="$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')"
umask 077
sed "s|CHANGE-ME-CHANGE-ME-CHANGE-ME-CHANGE-ME|${SECRET}|" config.yaml.sample > config.yaml
chmod 600 config.yaml
echo "Created config.yaml (mode 600). Email is off: review links are written to server.log."
