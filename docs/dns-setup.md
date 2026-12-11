# DNS setup: Hover registrar → DigitalOcean DNS

The domain `m70serialnumbers.com` is registered at Hover, but its DNS is
hosted on DigitalOcean. That lets certbot's `certbot-dns-digitalocean`
plugin create the `_acme-challenge` TXT records Let's Encrypt needs for
DNS-01 validation.

## 1. Add the domain in DigitalOcean first

Do this before touching Hover so the zone already exists when the
delegation takes effect.

1. Log in to the DigitalOcean control panel.
2. Go to **Networking → Domains**.
3. Enter `m70serialnumbers.com`, pick the project, and click **Add Domain**.
4. DigitalOcean creates the zone with three `NS` records:
   - `ns1.digitalocean.com`
   - `ns2.digitalocean.com`
   - `ns3.digitalocean.com`

You can add the droplet's `A` records now or later; the zone just has to
exist.

## 2. Check DNSSEC at Hover

DigitalOcean DNS does not support DNSSEC. If DNSSEC (DS records) is turned
on for the domain at Hover, the domain will fail to resolve once the
nameservers change.

1. Log in at <https://www.hover.com> and open **Domains →
   m70serialnumbers.com**.
2. Look for **DNSSEC** on the domain's page (Advanced section). If any DS
   records are listed, delete them and wait for that change to take effect
   before going on.

New Hover registrations normally have DNSSEC off, so this is usually a no-op.

## 3. Change the nameservers at Hover

1. On the domain's **Overview** tab, find **Nameservers** and click **Edit**.
2. Replace Hover's nameservers (`ns1.hover.com`, `ns2.hover.com`) with:
   ```
   ns1.digitalocean.com
   ns2.digitalocean.com
   ns3.digitalocean.com
   ```
3. Click **Save**.

After this, any records on Hover's **DNS** tab (and Hover email forwarding,
if set up) stop being used. All records are managed in DigitalOcean from now
on.

## 4. Verify

The `.com` registry usually picks up the change within minutes, but
resolvers that cached the old delegation can hold it for up to 48 hours.

```sh
# Ask the .com registry servers directly (shows the change first).
# The answer is a referral, so read the AUTHORITY section (+short prints nothing).
dig +norec NS m70serialnumbers.com @a.gtld-servers.net | sed -n '/AUTHORITY SECTION/,/^$/p'

# Ask DigitalOcean's servers directly (shows the zone is there)
dig +short NS m70serialnumbers.com @ns1.digitalocean.com

# Ask a public resolver (may lag behind)
dig +short NS m70serialnumbers.com @1.1.1.1

# Registrar view
whois m70serialnumbers.com | grep -i "name server"
```

All of them should list the three `ns*.digitalocean.com` servers.

## 5. Records to add once the droplet exists

In **Networking → Domains → m70serialnumbers.com**:

| Type  | Hostname | Value                          | Notes                              |
|-------|----------|--------------------------------|------------------------------------|
| A     | `@`      | droplet IPv4                   |                                    |
| AAAA  | `@`      | droplet IPv6                   | only if IPv6 is enabled            |
| CNAME | `www`    | `@`                            | or separate A/AAAA records         |
| CAA   | `@`      | `0 issue "letsencrypt.org"`    | only Let's Encrypt may issue certs |

Do not add `_acme-challenge` records by hand; certbot creates and removes
them during issuance and renewal.
