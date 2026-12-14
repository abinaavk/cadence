# Cadence

Personal task and routine planner — Flask, SQLite, installable PWA, weekday schedules and offline sync.

**Tech stack:** Python, Flask, SQLite, Jinja, JavaScript, CSS, service worker and optional Web Push.

**Status:** TODO — owner to confirm active / finished / archived. See the existing verification notes for current implementation limits.


A personal task and routine planner using Python, Flask, SQLite, Jinja, vanilla JavaScript and plain CSS. Schedules use **Asia/Kolkata**, with Monday-first weeks.

## Delivery status 

All four application phases are implemented. The UI now follows [Folio Finance](https://github.com/abinaavk/folio-finance/tree/7fa6742a47348c52fe186ac85025f1449f76dcb7/src): self-hosted DM Sans, sage accents, white cards, compact headings and matching dark surfaces. The latest user direction replaces the earlier warm-cream concept. See [design references and usability changes](docs/design-folio.md).

The delivery includes installable PWA assets, offline task outbox and explicit conflict resolution, reminders with a separate worker, quick add, routine templates, countdowns, reflections/rest days, JSON/CSV transfer, private backups and deployment files. The existing public deployment is operator-managed through ATS Monitor. UI publication and live rollout are recorded separately in [acceptance](docs/acceptance.md). Actual push receipt and physical-device installation require a configured opt-in device.

The core includes single-user login, hashed passwords, opaque sessions, CSRF, category/task CRUD, checklist definitions and dated checklist snapshots, recurrence, complete/undo, skip/undo, rescheduling/carrying, history and conflict detection. All implemented screens use the same `/api/v1` API documented in [docs/api-v1.md](docs/api-v1.md).

## Run locally   

Requires Python 3.11+ with `venv` and `pip` (on Ubuntu, install `python3-venv`).

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
export CADENCE_COOKIE_SECURE=0
.venv/bin/flask --app wsgi init-db
.venv/bin/flask --app wsgi create-user
.venv/bin/flask --app wsgi run --host 127.0.0.1 --port 8002
```

Open `http://127.0.0.1:8002`. The setup command prompts for the only username and password; there is no public signup or default account. Use at least 12 characters. Do not pass a real password as a shell argument. The default database is `instance/cadence.sqlite`, excluded from source delivery. For a different database location, set `CADENCE_DATABASE` to an absolute file path in an existing private directory. Protect its directory with mode 0700 and use a restrictive process umask such as 0077.

`CADENCE_COOKIE_SECURE=0` is only for local HTTP development. HTTPS cookies are enabled by default. Configure `CADENCE_TRUSTED_HOSTS` as a comma-separated list for the real host. The app does not trust forwarded headers by default; the optional one-proxy setup is described in [docs/deploy.md](docs/deploy.md). Secrets and databases must stay outside static paths.

Development and Gunicorn use port **8002**. In the deployment recipe, Nginx listens separately on **8080** for Cloudflare Tunnel and proxies to Gunicorn on **8002**.

Production process smoke command (after initialization):

```sh
.venv/bin/gunicorn --bind 127.0.0.1:8002 --workers 2 wsgi:app
```

## ATS Monitor startup

Set the working directory to the repository root (for example `/opt/api/cadence`).
Use the virtual environment's Gunicorn with:

```sh
venv/bin/gunicorn --no-control-socket --bind 127.0.0.1:8002 --workers 2 wsgi:app
```

Hosts that default to `app:app` are also supported by `app.py`. The repository's
`gunicorn.conf.py` keeps port 8002 and disables the optional control socket so
Gunicorn does not try to write under a protected home directory. If your host
supplies a different config file, keep `--no-control-socket` in its start command.
Install the pinned `requirements.txt` before starting.

The default trusted hosts are `cadence.abinaavk.com,localhost,127.0.0.1`.
If ATS already sets `CADENCE_TRUSTED_HOSTS`, that value replaces the defaults;
set it to `cadence.abinaavk.com,localhost,127.0.0.1` for this deployment and restart.
Use hostnames only, without `https://` or URL paths.
Set `CADENCE_DATABASE` and `CADENCE_BACKUP_DIR` to private, writable persistent
paths outside a read-only release tree; create their directories for the service
user first. Load those same environment values when running `flask --app wsgi init-db` and the interactive `create-user` command. An existing database/account
should be preserved; account creation is only needed for a fresh install.
See [ATS troubleshooting](docs/deploy.md#ats-monitor-troubleshooting) for the
reported errors and verification steps.

## Choose weekdays like an alarm

1. Add a task and choose **Repeat → Chosen weekdays**.
2. Toggle **Mon** and **Wed**. The selected buttons and sentence confirm the rule.
3. Save. The task appears only on those weekdays, from the start date through an optional end date.

Each date has its own completion/checklist history. Completing Monday does not complete Wednesday. Editing offers **This occurrence** or **This and future**; changing a series leaves completed or individually changed occurrences intact. Weekly is once on a single selected day; chosen weekdays supports any nonempty combination.

Monthly dates 29–31 use the last day of shorter months and return to the requested day afterward. Every-N-day rules remain anchored to their start date. Carry/reschedule moves an existing obligation and retains its original date, including when a normal recurring task also falls on the destination date.

New tasks may start up to one year in the past. Creation projects through 60 days ahead (or the task's future start date). The UI materializes requested ranges through the explicit `POST /occurrences/ensure`; GETs do not generate data. Series edits accept an explicit effective date between today and one year ahead and cannot precede a previous series edit. The original obligations before that date are projected before the rule changes.

## Verification

```sh
.venv/bin/python -m pytest -q
.venv/bin/python -m playwright install chromium
.venv/bin/python tests/smoke_browser.py
```

The browser smoke uses a disposable account/database and closes its local server afterward. No test account is added to the application's database. Some minimal containers need Chromium OS libraries; if Playwright's bundled Node cannot launch but system Node is available, set `PLAYWRIGHT_NODEJS_PATH` to its absolute path. See [docs/acceptance.md](docs/acceptance.md) for recorded checks.

Runtime dependencies: Flask for HTTP/Jinja integration, Werkzeug for supported password hashing and HTTP utilities, Gunicorn for WSGI serving; the remaining runtime pins are their dependencies. Pytest verifies domain/API behavior; Playwright is a development-only browser smoke tool. There is no frontend framework or Node build step.

## Planner views

- **Today** starts with Your schedule and the completion count, then week dates, search and the checklist. Progress and supporting tools sit beside the agenda on desktop and below it on phones. It groups tasks into Morning, Afternoon, Evening and No time, with older overdue work above them. Its ring counts completed / active tasks for the selected day; a day without tasks shows a neutral empty state.
- **Week** shows all seven days in a horizontally scrollable planner. Drag a pending occurrence to another day or use the **Move** button with the keyboard or touch. Moving it leaves the recurring rule unchanged.
- **Month** counts completion against each obligation's original date. Select a cell to inspect those original obligations, including moved tasks with their new date labeled.
- **Stats** shows completion rate, daily/category counts, streaks within the selected date range, per-task streaks and tied best/worst days. Skips count as unfinished. Dates without tasks are neutral. Late completion is credited to the original date. Planned future work remains visible in a requested future range; streaks consider dates through today.
- **Tasks** has its own button in the phone bottom bar. **Settings** is the only place to change appearance and also contains sign out. The theme is saved to the account and restored on reload. `N` opens Add task and `/` focuses search when not typing. `G` then `T/W/M/S` navigates; `Esc` closes dialogs. Swipe right in Today completes a task, with the checkbox available for completion and undo.

Each task has direct Edit and Move buttons. The **···** button opens labeled Reminders, History, Skip/Undo skip and Remove actions, with a bottom sheet on phones. Removing still asks whether to remove this occurrence or future tasks. Escape, Close and tapping outside dismiss the menu.

The DM Sans font is bundled with its license in `cadence/static/fonts/`; the app uses no external font request. Reduced-motion preferences disable nonessential transitions.

## Offline and reminders

Load the app online once. It saves loaded ranges and a rolling week of Today data on this device. Previously loaded task edits, completion, undo, movement and normal task creation work offline; pending actions survive reload. New definitions show a start-date placeholder until the server validates future repeats. Month/Stats show a labeled saved snapshot offline. Uncached information reports unavailable. Sync runs on launch, reconnect, focus and the Sync button. Conflicts present the local action and server state, with explicit keep/discard choices. Sign in again if the session expires; pending work stays intact. Resolve/sync pending work before signing out.

The manifest and icons support installation via the browser’s Install/Add to Home Screen action. Public shell/static assets use service-worker Cache Storage; personal data/outbox use IndexedDB. An update prompt waits until pending work is synced. The last known server clock is estimated offline and rendered in Asia/Kolkata; no browser timezone changes task dates.

To enable push, generate VAPID keys using `flask --app wsgi generate-push-keys --private-file /private/path/vapid.pem`, configure the environment as documented, and run `.venv/bin/python -m cadence.worker` as a separate process. In Settings → Reminders, choose Enable reminders and grant browser permission. Use the task’s **··· → Reminders** menu to add times, and Test notification to check the current device. Quiet hours defer delivery. Keep the worker running through systemd; no Gunicorn process schedules reminders. Due and overdue indicators work without notification permission. [Push subscription requirements](https://developer.mozilla.org/en-US/docs/Web/API/PushManager/subscribe) vary by browser/platform; real delivery was not exercised in this build.

## Tasks and personal tools

Quick add on Today parses the example into an editable preview before creation. The Tasks navigation button lists all non-archived repeating tasks and their schedules. One-off tasks remain in the dated planner. Task templates are separate: School day, Weekend and Exam week examples can be added explicitly, edited and previewed before they schedule tasks. The existing `/routines` URL is preserved for bookmarks and installed clients. Today also offers countdowns, a saved end-of-day note and rest-day controls. Rest days keep streaks neutral while unfinished obligations remain in completion rates.

Settings contains JSON/CSV exports, staged import previews and automatic pre-import backups. JSON preserves all portable personal data; CSV preserves the documented subset and reports excluded settings/templates/reminder rules. Imports replace the reviewed sections and refuse stale previews. Database backups contain credentials and require password confirmation before download. Keep backup files private. The administrative CLI supports consistent backup, retention, restore and feed pruning.

## Deployment and final checks

[docs/deploy.md](docs/deploy.md) provides unprivileged Ubuntu setup, account initialization, systemd app/worker/daily backup units, local Nginx proxy, Cloudflare Tunnel, private key handling, upgrade/rollback and restore steps. Templates use an example hostname; no remote server/domain was configured by this delivery.

Run the cumulative API suite and all browser checks:

```sh
.venv/bin/python -m pytest -q
.venv/bin/python tests/smoke_browser.py
.venv/bin/python tests/smoke_offline.py
.venv/bin/python tests/smoke_extras.py
```

The browser scripts use disposable databases/accounts and close their servers. The acceptance record lists results and environment-specific browser setup. Production pins include Flask/Werkzeug/Jinja, Gunicorn, pywebpush and their dependencies; pytest/Playwright remain development-only. The self-hosted DM Sans variable font includes its license. No frontend framework or Node build step is required.


### Desktop and mobile workspace

Today uses a seven-day selector and an agenda grouped by time of day. Desktop places progress, repeating tasks and quick add beside the agenda; mobile uses a single column, fixed bottom navigation and a full-height task editor. Daily reflection expands when needed. The interface supports light/dark themes, keyboard navigation and reduced motion. See `docs/design-folio.md` for the design choices and responsive validation.

## Reuse

TODO: Confirm whether this project is intended for reuse and choose a project license. Existing dependency/font/vendor notices keep their own terms; they do not license this entire repository.
