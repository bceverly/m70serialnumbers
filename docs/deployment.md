# Production deployment

Target: the smallest DigitalOcean droplet, Frankfurt (`fra1`), Ubuntu 26.04
LTS. The site runs from the Debian package in
`ppa:bceverly/m70serialnumbers`: gunicorn listens on 127.0.0.1:8070 and
nginx serves HTTPS in front of it. Plain HTTP only redirects to HTTPS.

## 1. Droplet

1. **Create → Droplets**: region Frankfurt, image Ubuntu 26.04 (LTS) x64,
   the smallest Basic size, your SSH key, IPv6 enabled.
2. In **Networking → Domains → m70serialnumbers.com** add:

   | Type  | Hostname | Value                    |
   |-------|----------|--------------------------|
   | A     | `@`      | the droplet's IPv4       |
   | AAAA  | `@`      | the droplet's IPv6       |
   | CNAME | `www`    | `@`                      |
   | CAA   | `@`      | `0 issue "letsencrypt.org"` (exactly one CAA record) |

3. Basic hardening:

   ```sh
   adduser deploy && usermod -aG sudo deploy
   rsync -a ~/.ssh /home/deploy/ && chown -R deploy: /home/deploy/.ssh
   # In /etc/ssh/sshd_config.d/hardening.conf:
   #   PermitRootLogin no
   #   PasswordAuthentication no
   systemctl reload ssh
   ufw allow OpenSSH && ufw allow 'Nginx Full' && ufw enable
   apt install unattended-upgrades
   # 512 MB of RAM is tight; a 1 GB swap file gives headroom.
   fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
   echo '/swapfile none swap sw 0 0' >> /etc/fstab
   ```

## 2. Install the package

```sh
sudo add-apt-repository ppa:bceverly/m70serialnumbers
sudo apt install m70serialnumbers
```

This creates the `m70serialnumbers` service account,
`/etc/m70serialnumbers/config.yaml` (with a generated secret key),
`/var/lib/m70serialnumbers` (database and photos), migrates the database,
and installs:

| File | Purpose | On upgrade |
|---|---|---|
| `/etc/nginx/sites-available/m70serialnumbers` | the site: HTTP→HTTPS redirect, www→bare domain, proxy, rate limit | conffile: new versions are offered, your edits kept |
| `/etc/nginx/snippets/m70serialnumbers-proxy.conf` | proxy settings | conffile |
| `/etc/nginx/snippets/m70serialnumbers-ssl.conf` | **only** the certificate paths | created once, never touched again |

Later releases arrive with `sudo apt update && sudo apt upgrade`; the
package migrates the database and restarts the service itself.

## 3. Email (Gmail)

1. On the Gmail account, turn on 2-Step Verification, then create an App
   Password at <https://myaccount.google.com/apppasswords>.
2. `sudo -e /etc/m70serialnumbers/config.yaml` and set the `email` block:
   `enabled: true`, `username`/`sender`/`admin_address` to the Gmail
   address, `password` to the app password.

**DigitalOcean blocks outgoing SMTP (ports 25, 465 and 587) on many
droplets by default.** If review emails do not arrive and the journal shows
connection timeouts to smtp.gmail.com, open a support ticket asking for SMTP
to be unblocked for the droplet.

## 4. Certificate (Let's Encrypt, DNS-01 through DigitalOcean)

1. In DigitalOcean **API → Tokens → Generate New Token**: name it
   `certbot-m70`, choose **Custom Scopes** and give it every `domain`
   permission (read, create, update, delete), nothing else.
2. On the droplet:

   ```sh
   sudo apt install certbot python3-certbot-dns-digitalocean
   sudo install -m 600 /dev/null /etc/letsencrypt/digitalocean.ini
   sudo -e /etc/letsencrypt/digitalocean.ini
   #   dns_digitalocean_token = <the token>
   sudo certbot certonly \
     --dns-digitalocean \
     --dns-digitalocean-credentials /etc/letsencrypt/digitalocean.ini \
     --dns-digitalocean-propagation-seconds 60 \
     -d m70serialnumbers.com -d www.m70serialnumbers.com \
     --deploy-hook "systemctl reload nginx"
   sudo certbot renew --dry-run
   ```

   The certificate lands in `/etc/letsencrypt/live/m70serialnumbers.com/`,
   which is exactly what the TLS snippet points at. Renewal runs from
   certbot's systemd timer and reloads nginx afterwards.

## 5. Enable the site and start

```sh
sudo ln -sf /etc/nginx/sites-available/m70serialnumbers /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
sudo systemctl enable --now m70serialnumbers
curl -I http://m70serialnumbers.com      # 301 to https://m70serialnumbers.com/
curl -s https://m70serialnumbers.com/healthz   # ok
```

Logs: `journalctl -u m70serialnumbers -f` and
`/var/log/nginx/m70serialnumbers.access.log` (no client IPs).

## Backups

Everything worth keeping is in `/var/lib/m70serialnumbers` (the SQLite
database and the photos) and `/etc/m70serialnumbers/config.yaml`.
DigitalOcean's droplet backups cover both; an offsite copy is on the
roadmap.
