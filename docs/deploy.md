# Ubuntu deployment handoff

These files are a deployment recipe, not evidence of a deployed service. A target Ubuntu host, public hostname and Cloudflare account/tunnel are required. The application was exercised locally; systemd, Nginx, public HTTPS, physical-device installation and actual push delivery must be checked on that host.

## 1. Account, release and environment

Install Python 3.11+, `python3-venv`, Nginx and Cloudflare's `cloudflared` package using its official installation instructions. Run the following as an administrator, adapting the release name and source location:

```sh
sudo useradd --system --home /var/lib/cadence --shell /usr/sbin/nologin cadence
sudo install -d -o cadence -g cadence -m 0700 /var/lib/cadence /var/lib/cadence/backups
sudo install -d -o root -g cadence -m 0750 /etc/cadence
sudo install -d -o root -g root -m 0755 /opt/cadence/releases
```

Copy the delivered source into `/opt/cadence/releases/RELEASE_NAME`, owned by root and readable by the service and Nginx users. Point `/opt/cadence/current` to that release. Keep the application tree read-only to the service. Create `/opt/cadence/venv` with `python3 -m venv`, then install `requirements.txt` with that environment's Python. Development dependencies and browsers are unnecessary in production. Preserve an earlier release and matching environment for rollback.

Copy `.env.example` to `/etc/cadence/cadence.env`, replace all placeholders, and set root:cadence ownership and mode 0640. Do not put this file or the database in the served application tree. No application signing secret is needed: server-side opaque session tokens are generated with Python's cryptographic secrets API.

The provided Nginx site is a **local Cloudflare Tunnel origin**. Gunicorn binds `127.0.0.1:8002`; Nginx binds `127.0.0.1:8080`. With this layout, set `CADENCE_PROXY_HOPS=1`. Nginx replaces forwarded headers, and the app trusts exactly one proxy. Do not expose Gunicorn directly or enable this trust setting for an untrusted proxy path. Require HTTPS at the Cloudflare edge. The origin sets the HTTPS scheme because the local tunnel connection itself uses HTTP; this is necessary for correct CSRF origin comparison and secure cookies.

## 2. Migrate and create the single account

Use a shell as the `cadence` user with the environment loaded, for example:

```sh
sudo -u cadence /bin/bash
cd /opt/cadence/current
set -a
. /etc/cadence/cadence.env
set +a
/opt/cadence/venv/bin/flask --app wsgi init-db
/opt/cadence/venv/bin/flask --app wsgi create-user
exit
```

The account command prompts interactively; use at least 12 characters. There is no public signup or default account. Migration must complete before starting services or upgrading code. Database directories use mode 0700 and processes use umask 0077.

## 3. Optional push keys

As the `cadence` user with the same environment and working directory, create a key in a temporary private directory owned by that user:

```sh
/opt/cadence/venv/bin/flask --app wsgi generate-push-keys --private-file /var/lib/cadence/vapid.pem
```

The command prints only the public key. Move the private file to `/etc/cadence/vapid.pem`, readable by `cadence` with mode 0600. Put the printed public key in `CADENCE_VAPID_PUBLIC_KEY` and your contact URI in `CADENCE_VAPID_SUBJECT`. Never regenerate keys casually: existing browser subscriptions are bound to them. Retain private keys with restricted backups. If push is not configured, leave the reminder service disabled; due/overdue indicators continue to work.

## 4. Nginx, systemd and tunnel

Copy `deploy/cadence*.service` and `deploy/cadence-backup.timer` to `/etc/systemd/system/`. Copy `deploy/nginx.conf` to `/etc/nginx/sites-available/cadence`, replace the example hostname, and enable it with a symlink in `sites-enabled`. Validate before restarting:

```sh
sudo nginx -t
sudo systemd-analyze verify /etc/systemd/system/cadence.service /etc/systemd/system/cadence-reminders.service /etc/systemd/system/cadence-backup.service /etc/systemd/system/cadence-backup.timer
sudo systemctl daemon-reload
sudo systemctl enable --now cadence.service cadence-backup.timer
sudo systemctl reload nginx
# Only after configuring VAPID:
sudo systemctl enable --now cadence-reminders.service
```

Create a named Cloudflare Tunnel under your own account, route the chosen hostname to it, and adapt `deploy/cloudflared.example.yml`. Store its credentials in `/etc/cloudflared/` with access restricted to its service user. Install/start the Cloudflare Tunnel service using Cloudflare's instructions. The tunnel forwards only the specified hostname to local Nginx; its final rule returns 404. Enable an HTTPS redirect at the public edge. No inbound application port needs to be opened in the firewall.

References: [Cloudflare named tunnel setup](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/get-started/create-local-tunnel/), [Nginx proxy module](https://nginx.org/en/docs/http/ngx_http_proxy_module.html), [Werkzeug proxy handling](https://werkzeug.palletsprojects.com/en/stable/middleware/proxy_fix/).

## 5. Verify on the target

- `curl --fail http://127.0.0.1:8002/api/v1/health`, then the same path on the public HTTPS hostname, returns `ok`.
- Login over public HTTPS, add a Mon + Wed task, complete/undo it, open Week/Month/Stats and check that cross-origin writes are rejected.
- Check the session cookies are Secure, HttpOnly and SameSite=Strict. The original host and HTTPS scheme must reach Flask through Nginx correctly.
- Install using the browser menu or Install app button. On iOS, use Add to Home Screen. Load a week online, then test airplane mode, reload, edit and reconnect. Saved tasks must remain present and pending count return to zero.
- In More → Reminders, explicitly allow notifications, add a reminder from Task options and send one test. Record the browser/OS result. Push support and delivery depend on platform, permission and network; the local tests mock transport.
- Run the backup service and inspect `systemctl list-timers`, `journalctl -u cadence -u cadence-reminders` and Nginx logs. Journald handles rotation; use Ubuntu's Nginx logrotate configuration for the added access/error log files. Do not enable request-body logging.

## 6. Backup, retention, upgrade and restore

`flask --app wsgi backup --retain` uses SQLite's online backup interface and checks integrity plus a SHA256 checksum. The daily timer runs around 02:15 Asia/Kolkata, including catch-up after downtime. Retention keeps the most recent snapshot for each of 14 distinct days and 8 distinct ISO weeks; overlapping snapshots count once. This applies to all recorded snapshots, including manual/import backups. Backups are mode 0600 under `/var/lib/cadence/backups`. Copy verified snapshots to a separate encrypted destination using your preferred backup service; this delivery does not configure an external destination.

Backup files include password hashes, sessions and push credentials. Portable JSON/CSV exports exclude those credentials and are the normal personal-data transfer mechanism. Browser backup downloads require password confirmation and expire after five minutes. Export JSON preserves the full portable data; CSV preserves the subset documented in `api-v1.md`.

Before an upgrade: create and copy a verified backup; stop app/reminder services; install the new release/environment; migrate; switch `current`; restart; run the health and login checks. If migration fails, keep services stopped and inspect the error. Code rollback is safe only with a compatible schema; otherwise restore the matching pre-upgrade database snapshot.

To restore, stop **both** app and reminder services. As the `cadence` user with the environment loaded, run:

```sh
/opt/cadence/venv/bin/flask --app wsgi restore /absolute/path/to/verified-snapshot.sqlite
```

The CLI requires confirmation that services are stopped, checks integrity/schema/account count, and creates a pre-restore snapshot before using SQLite backup to restore the selected file. It revokes all sessions/devices, disables subscriptions and changes the sync epoch. Restart services, log in again and register a fresh browser device before syncing; old pending actions remain available for explicit reconciliation. Enable reminders again on each intended device. Verify data counts and complete/undo, then perform an offline/reconnect check. An automated restore drill against a disposable database is included in the acceptance suite.

The backup service also runs `prune-sync`, retaining 30 days of change feed. Old clients rebootstrap without deleting their outbox. Operation IDs and entity tombstones are retained indefinitely in this version for safe retries/history. Backups and imports/restore remain administrative data changes: review the selected file/preview first.

## ATS Monitor troubleshooting

If logs show `ModuleNotFoundError: No module named 'app'`, the host is launching
`app:app` instead of the original `wsgi:app`. Both entry points now expose the
same Flask application. Update the repository checkout and set the working
directory to its root (for example `/opt/api/cadence`). Use:

```sh
venv/bin/gunicorn --no-control-socket --bind 127.0.0.1:8002 --workers 2 wsgi:app
```

The second reported error, `Read-only file system: '/home/abi/.gunicorn'`, is
Gunicorn's optional control socket trying to create its default directory.
It is disabled in the repository config and explicitly in the command above.
Keep that flag if ATS replaces the config or launches from a different directory.
This follows [Gunicorn's control settings](https://gunicorn.org/reference/settings/#control_socket_disable).
The pinned requirements support this flag; reinstall them when updating.

If the response says `Host 'cadence.abinaavk.com' is not trusted`, Gunicorn
is running but the trusted-host list excludes the public domain. The default
list now includes that exact hostname, `localhost` and `127.0.0.1`. An explicit
`CADENCE_TRUSTED_HOSTS` environment value replaces this list. In ATS
Configuration, set that value to:

```text
CADENCE_TRUSTED_HOSTS=cadence.abinaavk.com,localhost,127.0.0.1
```

Enter hostnames only, without a scheme or path. Save and restart/redeploy so
the workers load the new environment. Updating the repository alone does not
replace an existing ATS environment setting. Other deployments should supply
their own exact list. Host validation remains enabled; unrelated domains and
sibling subdomains are rejected, following [Flask trusted-host validation](https://flask.palletsprojects.com/en/stable/config/#TRUSTED_HOSTS).

Configure `CADENCE_DATABASE` and
`CADENCE_BACKUP_DIR` in private writable persistent directories accessible to the
ATS service user, outside a read-only checkout. The app no longer creates its
local `instance/` directory when an external database is configured. Run
`venv/bin/flask --app wsgi init-db` with the same environment before starting;
use `create-user` interactively only for a fresh database. Preserve existing
user data, and do not put passwords in a start command.

After updating, restart/redeploy Cadence in ATS, then check:

```sh
curl --fail http://127.0.0.1:8002/api/v1/health
curl --fail https://cadence.abinaavk.com/api/v1/health
```

Both should return `ok`. Verify login and one task completion afterward. The
source fixes and local smoke checks do not establish that ATS has deployed the
new commit; its running revision and public checks must be verified separately.


### Cached interface after an update

Pages use release-specific `/assets/<content-hash>/...` URLs so CSS, fonts and
JavaScript dependencies update together. Route `/assets/` through Gunicorn
(the supplied Nginx catch-all already does); do not alias it to `/static/`.
Restart all Gunicorn workers after replacing release files, so each computes
the same content hash from the final static files and templates. The service
worker script stays at `/sw.js` with no-store headers.

After ATS Update now and Restart/Redeploy, reopen Cadence online. Once sync
shows 0 pending, choose Update ready near Sync. If that action is absent, close
all Cadence tabs and reopen. A private tab is a quick check of the current UI.
Clearing site data is unnecessary and would discard unsynced offline actions.
