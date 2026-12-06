# Phase acceptance record

## Phase 1 — core and weekday selection

Verified on 2026-12-05. The architecture was approved before implementation. The user's alarm-style weekday request refines the already-approved chosen-weekday rule.

| Check | Command / method | Result |
| --- | --- | --- |
| Domain and API acceptance | `.venv/bin/python -m pytest -q` | **41 passed** |
| Live browser flow | `.venv/bin/python tests/smoke_browser.py` | **Passed**, Chromium, no page errors |
| Mobile layout | Browser viewport 390 × 844 | No horizontal page overflow; labeled weekday toggles selectable |
| Desktop layout | Browser viewport 1365 × 900 | Task list and explicit occurrence/series editing work |
| Production-server configuration | `.venv/bin/gunicorn --check-config wsgi:app` | Passed |
| JavaScript syntax | `node --check cadence/static/js/app.js` and `api.js` | Passed |
| Dependency compatibility | `.venv/bin/python -m pip check` | No broken requirements |
| Requested Python style | AST scan of application and tests | No f-strings |

The API suite verifies authentication, wrong-password throttling, login CSRF, mutation CSRF/origin rejection, session rotation and revocation, password changes, repeat-safe migrations and single-account setup. Core cases cover task/category creation and archive, search, version conflict/rollback, occurrence completion/undo with ordered history, checklist resets and snapshot preservation, automatic/manual missed-task actions, date-range bounds, pagination and read-only GET behavior.

Recurrence checks include **Monday + Wednesday only**, Sunday weekly repetition, anchored N-day repetition, one-off tasks, monthly dates 29/30/31 in leap and ordinary years, end dates, invalid weekday masks/rule fields, retry uniqueness, India midnight and due-time boundaries. Series editing preserves completed, individually edited and past occurrences while replacing untouched future projections.

The browser smoke starts a real local Flask server with a disposable database/account and uses the actual Jinja/JavaScript UI. It signs in, adds Physics revision, selects Mon and Wed, checks the summary, saves, completes, undoes, confirms an empty Tuesday and a scheduled Wednesday, switches to desktop, opens the explicit series edit, confirms the saved weekday selection, adds Friday and confirms Friday's occurrence. It then closes the browser and local server. Screenshots are produced in `output/`.

This container required test-only setup: a local pip bootstrap, `PLAYWRIGHT_NODEJS_PATH=/usr/local/bin/node`, and downloaded Chromium shared libraries/fonts extracted under `/tmp/cadence-browser-runtime`. The successful command used:

```sh
FONTCONFIG_FILE=/tmp/cadence-browser-runtime/fonts.conf \
LD_LIBRARY_PATH=/tmp/cadence-browser-runtime/root/usr/lib/x86_64-linux-gnu \
PLAYWRIGHT_NODEJS_PATH=/usr/local/bin/node \
.venv/bin/python tests/smoke_browser.py
```

These paths describe this verification environment, not application runtime dependencies or deployment requirements. A normal development machine with Playwright's documented Chromium dependencies runs the simpler command above. Production password hashing was exercised in the live browser test; the API suite uses an isolated faster hash setting.

## Phase 2 — concept 3 interface and views

Verified on 2026-12-05. The authenticated home-screen selection was **“The concept 3 image is good for the ui”**. That choice supplies the styling reference for this phase. The app follows the selected cream/terracotta/olive direction; exact Folio matching is not claimed.

- `.venv/bin/python -m pytest -q`: **45 passed**, including all 41 core tests. New fixed-data cases cover empty rates/read-only GETs, timeline groups and priority filters, Monday-normalized week groups, original-date month attribution after movement, late credit, skips, category samples, neutral unscheduled days, per-task/daily streaks and best/worst ties.
- Live Chromium smoke: **passed** at 390 × 844 and 1365 × 900, with no page errors or document overflow. The original Mon + Wed save/complete/undo/series edit flow still passes. Additional checks exercise Week movement by the keyboard-accessible date dialog and drag-and-drop, all seven week columns, Month historical detail, Stats, priority filtering, theme persistence on reload, reduced motion, completion focus retention and timeline order.
- Screenshots inspected for mobile/desktop Today, Week, Month and dark Stats. The progress ring's actual SVG stroke is checked in the browser. The bundled licensed DejaVu Serif font preserves serif headings in minimal environments.
- `.venv/bin/gunicorn --check-config wsgi:app`: passed. `node --check` for `app.js`, `api.js`, `views.js`: passed. `.venv/bin/python -m pip check`: no broken requirements. Application and test AST scan: no f-strings.

Use the browser command above with `PLAYWRIGHT_BROWSERS_PATH=/tmp/folio-playwright` for this container's existing Chromium installation. The normal documented Playwright installation works on a regular development machine.

The source bundle excludes virtual environments, databases, credentials, generated test data, caches and task metadata. Demo tasks in the screenshots exist only in the disposable browser test database. Phase 2 acceptance passed before the next phase was queued.

## Phase 3 — PWA, offline sync and reminders

Verified on 2026-12-05, before phase 4 implementation.

- Cumulative `pytest -q`: **54 passed**. Added operation deduplication/content mismatch, conflict details and dependent-action waiting, transactional feed and cancellation tombstones, expired cursor bootstrap, device revocation, expired-session rejection and replay after login, checklist sync and invalid-operation rollback.
- Reminder checks cover overnight quiet hours, persistent jobs, completion cancellation, restart after an expired lease, transient retry, expired-subscription removal, subscription URL/key validation, per-task reminder validation and test-notification throttling.
- Original mobile/desktop browser flow: **passed** after correcting an initial sync refresh that closed task options.
- `tests/smoke_offline.py`: **passed** in Chromium at 390 × 844. Verified 192/512 manifest icons, active real service worker, offline shell reload, complete/undo, outbox persistence across reload, occurrence editing and task creation offline, four ordered actions on reconnect, final persistence after reload and no page errors.
- Public shell/static assets alone use Cache Storage; personal responses and outbox use IndexedDB. Cached ranges remain available after feed bootstrap. A rolling seven-day Today horizon is warmed online; uncached data is labeled unavailable. New offline definitions show a pending schedule until validated. Month/stats cached snapshots refresh after sync.
- Push delivery was mocked; no real user device, notification consent or configured VAPID identity was available. Real push receipt and installation on iOS/Android remain environment checks, not claimed results. In-app due/overdue indicators work independently.


## Phase 4 — extras and deployment handoff

Verified on 2026-12-05, after the phase 3 gate passed.

| Final check | Command / method | Result |
| --- | --- | --- |
| Cumulative domain/API suite | `.venv/bin/python -m pytest -q` | **67 passed** |
| Original planner browser acceptance | `.venv/bin/python tests/smoke_browser.py` | **Passed**, 390 × 844 and 1365 × 900, no page errors |
| Offline/reconnect browser acceptance | `.venv/bin/python tests/smoke_offline.py` | **Passed**, real worker, offline reload/complete/undo/edit/create/move and reconnect |
| Final extras and transfer browser acceptance | `.venv/bin/python tests/smoke_extras.py` | **Passed**, mobile/desktop, no page errors |
| Production WSGI configuration | `.venv/bin/gunicorn --check-config wsgi:app` | Passed |
| Runtime package compatibility | `.venv/bin/python -m pip check` | No broken requirements |
| JavaScript | `node --check` on every application JS file | Passed |
| Requested Python style | AST scan of all application/test Python | No f-strings |

New domain/API cases cover the exact quick-add example and ambiguity warnings; template preview without mutation, editable examples and repeated apply IDs; one active focus session, pause/reload/resume/stop, server-clock actual accounting and event retry; declared rest-day neutrality without changing completion rates; date-only and timeful countdowns; unique/versioned daily notes; full portable JSON and documented CSV round trips, formula protection, invalid-reference/value rollback, stale-preview rejection, excluded credentials, running-focus export snapshots and pre-import backups; password-confirmed backup downloads and a real SQLite restore drill. Additional reminder cases verify scheduled quiet-hour deferral and generated VAPID keys parsed by the actual transport dependency.

The final extras browser flow uses real HTTP/UI interactions for editable natural-language preview, task-linked focus start/pause/navigation/reload/resume/stop, saved reflections/rest days, per-task reminders, a second-device edit while offline and explicit Keep my action conflict resolution, countdown creation, routine examples/edit/preview/application, password-confirmed database backup download, portable JSON download and reviewed re-import. It verifies restored data and responsive layout. The fixed-clock offline test checks task presence independently of UUID sort order. Offline movement is checked across separately cached dates.

Final browser commands in this container use the font/library/Node environment above and `PLAYWRIGHT_BROWSERS_PATH=/tmp/folio-playwright`. Each test creates a temporary database/account, runs a private local server and shuts it down afterward. Screenshots contain only disposable demo tasks. Source delivery excludes environments, databases, secrets, caches, generated screenshots and runtime task metadata.

## Delivery and environment limits

All four application phases are delivered. README, API documentation and Ubuntu systemd/Nginx/Cloudflare Tunnel/backup/restore instructions are included, along with service/site/tunnel templates and pinned dependencies. The chosen design is concept 3, warm cream/terracotta/olive, with a dark theme. Exact Folio matching is not claimed because no Folio references were provided; the authenticated concept selection supplied the design direction.

The app **has not been deployed**. No Ubuntu target, domain, tunnel credentials or real opt-in push device was supplied. This container has no Nginx/systemd validation binaries, so service/site startup validation and public HTTPS checks remain in the target-host checklist in `docs/deploy.md`. No production service or private account was created. Manifest/icon/real-service-worker offline behavior was verified in Chromium; physical-device installation and real push receipt remain unverified. Push transport is mocked in acceptance except for local key-generation compatibility.

Offline scope is explicit: loaded ordinary tasks and a rolling seven-day Today cache support edits, checklist completion, complete/undo, skip/move and normal task creation. New recurring schedules remain pending validation; Month/Stats use labeled saved snapshots offline. Uncached history and connection-dependent extras report unavailable. Real push remains browser/permission/network dependent, with in-app due indicators as fallback.


## Port 8002 and public source handoff — 2026-12-05

- Development instructions, Gunicorn default configuration and systemd bind use `127.0.0.1:8002`. Nginx proxies to that address; its separate Cloudflare Tunnel listener remains `127.0.0.1:8080`.
- Cumulative API/domain checks: `.venv/bin/python -m pytest -q` — **67 passed**.
- `.venv/bin/gunicorn --check-config wsgi:app` — passed.
- Started Gunicorn with its default configuration and a disposable database path; `GET http://127.0.0.1:8002/api/v1/health` returned HTTP 200 and `ok`. The test process was stopped afterward.
- Source publication excludes `.env`, databases, private keys, backups, virtual environments, generated output and local Paperclip state.
- This verifies the local port change. Target Ubuntu service/Nginx startup and public deployment still require the target host.

## ATS startup repair — 6 December 2026

All three supplied ATS Monitor screenshots were inspected. They show
`ModuleNotFoundError: No module named 'app'`, followed by a Gunicorn worker boot
failure, and a separate optional control-socket write error under
`/home/abi/.gunicorn`.

- Added `app.py` as an alias for the existing `wsgi:app` application so managed
  hosts using `app:app` can start it. The Gunicorn config also sets `wsgi_app`.
- Disabled Gunicorn's optional control socket in the repository config and the
  systemd command, avoiding writes to a protected home directory.
- When `CADENCE_DATABASE` is configured, startup no longer creates `instance/`
  in the release tree. Persistent database/backup directories still need to be
  writable by the service user.
- `.venv/bin/python -m pytest -q`: **69 passed**, including external-database
  startup without directory creation and equivalent application entry points.
- `gunicorn --check-config app:app` and `gunicorn --check-config wsgi:app`: passed.
- Real two-worker Gunicorn launches of `app:app`, `wsgi:app`, and the config-only
  default each returned health HTTP 200 and a CSRF bootstrap token on **8002**.
  Each ran from a read-only release copy with a separate initialized database
  and a forbidden control-socket path. No local instance directory was created.
  All smoke servers were stopped afterward.
- README and deployment guide include ATS settings, startup command, persistent
  data setup, trusted-host configuration and post-update checks.

The ATS host has not been changed by this run. Its deployment revision, startup,
public HTTPS and login remain to be verified after the operator updates/redeploys.


## Public hostname repair — 2026-12-06

The operator reported `Host 'cadence.abinaavk.com' is not trusted` after the
startup repair. A public HTTPS health request reproduced HTTP 400 before this
change. The default host list previously allowed only localhost and 127.0.0.1.

- Added the exact deployment hostname `cadence.abinaavk.com` to the defaults
  and `.env.example`. No wildcard or sibling-domain trust was introduced.
- Explicit `CADENCE_TRUSTED_HOSTS` environment values still replace defaults;
  ATS must use `cadence.abinaavk.com,localhost,127.0.0.1` if it sets that variable.
  README and deployment troubleshooting explain the value and restart step.
- The new public-host login regression failed with HTTP 400 before the fix.
- `.venv/bin/python -m pytest -q`: **74 passed** after the fix. Host checks cover
  HTTPS login, CSRF bootstrap, session reuse, Today, cross-origin rejection,
  unrelated/lookalike/sibling host rejection and an explicit environment override.
- A disposable two-worker Gunicorn launch on **8002** returned health HTTP 200
  and a CSRF token with the public Host header, and HTTP 400 with an unrelated
  Host header. The server was stopped and its temporary database removed.

ATS configuration and update/restart cannot be operated from this session.
The live HTTPS deployment remains unverified after publication; the operator
must update/restart it and confirm the login page opens. Existing databases and
accounts do not need to be recreated for this configuration-only repair.

## Folio-inspired usability refresh — 6 December 2026

Latest user direction: inspect `folio-finance` and improve Cadence's theme, fonts, widgets and usability. This supersedes the initial concept 3 visual direction; the approved stack, domain rules and phases remain intact.

Read Folio's `src/styles.css`, `src/main.jsx`, `src/App.jsx` and `src/ui.jsx` at commit `7fa6742a47348c52fe186ac85025f1449f76dcb7`. Implemented self-hosted DM Sans (OFL license included), Folio's sage palette and light/dark surfaces, compact headings, white task cards, outlined navigation, direct desktop Routines, daily summary widgets and accessible touch controls. Date/search remain visible; optional filters expand. Edit and Focus are directly available; notes/checklists and less common actions expand. Simplified the editor while preserving alarm-style weekdays and occurrence/series scope. Empty searches offer Clear filters; empty dates offer Add your first task. Reflection summary now updates after task completion. Service-worker cache advanced to `cadence-shell-v5` and includes the font. See `docs/design-folio.md` for exact sources and adaptations.

| Verification | Result |
| --- | --- |
| `.venv/bin/python -m pytest -q` | **74 passed** |
| `tests/smoke_browser.py` | Passed: login, font load, empty-day CTA, Mon+Wed, complete/undo, series edit, week move and drag, month details, theme persistence, search recovery, widgets, keyboard focus and reduced motion; no page errors |
| Browser widths | 390×844, 1365×900; additional no-overflow/44px Add checks at 320px and 768px |
| `tests/smoke_offline.py` | Passed: active service worker, offline reload, complete/undo/edit/create, persistent outbox, reconnect, move between cached days; no page errors |
| `tests/smoke_extras.py` | Passed: quick add, focus pause/reload/resume/stop, review/rest day, reminder, explicit conflict resolution, countdowns, routine edit/apply, backup download and JSON transfer; no page errors |
| Gunicorn config, JS syntax, `git diff --check` | Passed |
| Visual inspection | Mobile light/dark, desktop Today and weekday editor inspected from real rendered screens |

Browser command uses `PLAYWRIGHT_BROWSERS_PATH=/tmp/cadence-playwright`, `PLAYWRIGHT_NODEJS_PATH=/usr/local/bin/node`, `FONTCONFIG_FILE=/tmp/cadence-browser-runtime/fonts.conf` and `LD_LIBRARY_PATH=/tmp/cadence-browser-runtime/root/usr/lib/x86_64-linux-gnu`. Checks use disposable accounts/databases and stop their local servers.

The release changes presentation and UI interactions only. No schema migration, account recreation, production-data mutation or port change is required. Previous startup and trusted-host repairs are preserved. Publication is distinct from ATS deployment: the operator must use Update now and Restart/Redeploy, then open Cadence. Installed clients can use Update ready after the new worker downloads. No ATS terminal or administration capability is available in this run; live private task flow remains unverified without that rollout/account access.

## Desktop and mobile redesign — 6 December 2026

After the user rejected the first visual refresh, rebuilt the presentation around the daily agenda using the public frontend-design skill. Desktop has a supporting column; mobile has bottom navigation, a compact agenda and a full-height editor. Both retain Folio's DM Sans and sage family. The new week strip changes the actual selected date, preserves keyboard focus and updates date-specific reflections/rest days. Optional reflection stays collapsed. Notification text does not intercept taps; scroll spacing protects controls from the fixed bottom bar.

| Check | Result |
| --- | --- |
| `.venv/bin/python -m pytest -q` | **74 passed** |
| `tests/smoke_browser.py` | Passed: task creation/editing, Mon+Wed recurrence, complete/undo, selected-day navigation, keyboard focus after a day change, empty-day actions, search/filter recovery, planner movement, calendar detail, themes, reduced motion and no page errors |
| Responsive browser checks | No document overflow at 320, 390, 768, 1024, 1365 and 1920px; desktop agenda/support columns checked; mobile editor fills the 844px viewport; selected-day and weekday controls retain 44px targets |
| Date-specific reflection | Week strip opens Tuesday's note, Monday stays separate, and returning to Tuesday restores its saved note |
| `tests/smoke_offline.py` | Passed with v6 cached shell: offline reload, complete/undo, edit/create, persistent outbox, replay/reconnect, cached-day moves and no page errors |
| `tests/smoke_extras.py` | Passed: quick add, focus recovery, expanded reflection/rest day, reminders, explicit conflict resolution, countdown, routines, password-unlocked backup and reviewed JSON import/export; no page errors |
| Gunicorn config, JS syntax and `git diff --check` | Passed |
| Visual inspection | Populated desktop and mobile, dark mobile, mobile empty state and weekday editor inspected from real rendered screens |

The extras browser flow caught a notification intercepting the Sync action after the footer relocation. Fixed non-interactive notification hit testing and document scroll padding, then reran the affected flow successfully. This is resolved test evidence, not a remaining failure.

Browser runs use `PLAYWRIGHT_BROWSERS_PATH=/tmp/cadence-playwright`, `PLAYWRIGHT_NODEJS_PATH=/usr/local/bin/node`, `FONTCONFIG_FILE=/tmp/cadence-browser-runtime/fonts.conf` and `LD_LIBRARY_PATH=/tmp/cadence-browser-runtime/root/usr/lib/x86_64-linux-gnu`. All accounts/databases are disposable; local test servers stop afterward. No production task data or credentials were accessed.

Port stays **8002**. No migration or account recreation is needed. Cache version is `cadence-shell-v6`. The ATS operator must use Update now and Restart/Redeploy; an installed client can then accept Update ready after syncing pending work. Publishing source and local screenshots does not verify that live rollout. The desktop/mobile user review and rollout confirmation remain pending.


## Cached release diagnosis and repair — 2026-12-06

The Firefox screenshot shows the latest page structure (including the routine
prompt) with obsolete CSS: horizontal progress metrics and an unstyled routine
card. Public checks at 07:24 UTC returned HTTP 200 and byte-identical CSS and
v6 worker relative to the published redesign. The live CSS response had a
four-hour cache lifetime. This establishes that current server files are
available; the affected browser's exact cache contents remain inaccessible.

Release-specific `/assets/<content-hash>/...` URLs now cover the CSS, font and
entire relative JavaScript module graph. An old worker/HTTP cache cannot reuse
legacy `/static/` files for the new page. The worker cache name and precache
list derive from the same release hash, including templates; its script remains
no-store. The update action retains the existing pending-outbox safeguard.
No IndexedDB, account, production task or database data is cleared.

Validation: **76 pytest checks passed**. `tests/smoke_update.py` reproduced an
old active worker with cached obsolete CSS, verified new styles bypass that
cache, accepted Update ready, retired the old cache and reloaded offline with
seven day buttons and no page errors. `tests/smoke_offline.py` passed offline
complete/undo/edit/create, outbox persistence, ordered replay and cached-day
moves. The upgraded mobile screenshot was visually inspected.

The fix requires ATS Update now and Restart/Redeploy; port remains 8002.
Then reopen Cadence and accept Update ready once the sync status says 0 pending.
The current public server redesign is verified; rollout of this additional
cache repair and the affected Firefox session remain separate checks.

## Button and settings usability — 6 December 2026

Inspected all five Chrome screenshots supplied with the latest feedback. Replaced the long settings page with General, Reminders, Your data, Account and Help sections; all five remain visible on phones. Form submits now have explicit types and primary styles. Export cards, device rows, file selection, secondary/destructive actions and busy states share consistent touch targets and spacing. Stats has category/date controls in one panel, working 7/30-day and monthly presets, and inline date-range validation.

Validation on this release:

- `.venv/bin/python -m pytest -q`: **76 passed**.
- `tests/smoke_controls.py`: keyboard section navigation and URL restoration, honest reminder availability, paired quiet-hour validation/save, disconnection of another browser, accessible export cards, failed countdown save with preserved input and successful retry, stats presets and invalid-range recovery, 320/390/768/1365/1920px layouts, 44px settings targets, light/dark themes, no page errors.
- `tests/smoke_browser.py`: planner/editor/recurrence/complete/undo/move/calendar/theme/search/reflection/focus and responsive checks passed. Updated assertions for the theme action's new accessible labels.
- `tests/smoke_extras.py`: quick add, focus persistence, reflection, rest day, task reminder, sync conflict resolution, countdown, routine seed/edit/apply, private backup download and reviewed JSON export/import passed through the new settings sections.
- `tests/smoke_offline.py`: offline reload, completion/undo, saved outbox, edit/create, ordered reconnect replay and cached day navigation passed.
- `tests/smoke_update.py`: obsolete-worker CSS bypass, update activation, retirement of the old cache and offline reload passed.
- JavaScript syntax checks passed for app, controls, extras and PWA modules. Visually reviewed phone Settings/Reminders/Data/Account/Stats and desktop dark/light Data views.

Browser commands use `PLAYWRIGHT_BROWSERS_PATH=/tmp/cadence-playwright`, `PLAYWRIGHT_NODEJS_PATH=/usr/local/bin/node`, `FONTCONFIG_FILE=/tmp/cadence-browser-runtime/fonts.conf` and `LD_LIBRARY_PATH=/tmp/cadence-browser-runtime/root/usr/lib/x86_64-linux-gnu`. All test accounts/databases are disposable; local servers stop afterward. Screenshots are previews of the tested source, not evidence of production rollout. Port remains **8002**; no migration or account recreation. ATS must update and restart this release; installed clients accept Update ready once pending work is synced. Real push delivery and physical-device review remain target-environment checks.

## 2026-12-06 — Phone Routines navigation and Today guidance

The user's latest request adds a directly visible Routines button to phone navigation and asks for a more useful Today page.

- Phone bottom navigation now exposes Today, Week, Month, Stats, Routines and Settings. All six links remain visible with at least 44px targets at 320px width; Routines shows its active state.
- Today begins with the existing progress ring and honest counts, followed by the next pending task, its scheduled time/estimate, Start focus, View task and an overdue review shortcut. Timed tasks follow the agenda; untimed ties use priority. Skipped tasks do not inflate the To do count. Empty/completed and filtered plans have distinct guidance.
- Selected dates and filters also apply to the overview. Other dates offer Back to today; Start focus appears for the current date. Loading hides stale next-task actions; a failed request replaces them with Try again.
- Retained Folio-inspired DM Sans and sage light/dark surfaces. Progress and next-task cards sit above the agenda on both PC and mobile. Existing routine, countdown, quick-add and reflection tools remain available.

Validation: `.venv/bin/python -m pytest -q` — **76 passed**. Browser checks used the existing Chromium runtime with its prepared shared libraries and font configuration. **Five flows passed**: `tests/smoke_today.py`, `tests/smoke_browser.py`, `tests/smoke_controls.py`, `tests/smoke_offline.py`, and `tests/smoke_update.py`. Today specifically covers 320/390/760/768/1024/1365/1920px layouts, navigation target sizes, routine navigation/current state, real task selection, focus linkage, overdue navigation, completion/undo, filter clearing, alternate dates, failed-load retry and empty/completed states. Existing planner flow verifies weekday scheduling, movement, calendar, theme, keyboard focus and reflection. Offline/reconnect and installed-client cache upgrades pass. No unexpected browser page errors.

Previews in `output/cadence-today-light-mobile.png`, `output/cadence-today-dark-mobile.png`, and `output/cadence-today-desktop.png` use disposable sample data. The public login returns HTTP 200 but currently references asset version `aab919cb05c52322a0e9`; the tested source produces `e5a1e10e654fb1c785be`. ATS rollout and private physical-device review remain operator checks. Port remains 8002, with no database changes.

## 2026-12-06 — User-directed branding, Settings-only theme and Focus removal

This revision supersedes the Focus action described in the preceding Today release. The user's newer request is: remove the theme button from all pages except Settings, change the logo across the website, and remove Focus.

- Removed the global theme button. The light/dark/system selector in Settings is now the sole visible theme control, and saved preferences still apply across pages and reloads.
- Replaced the letter icon with a custom sage rhythm mark in the header and sign-in page, added a matching SVG browser favicon, and exported matching 192px/512px maskable app icons. The manifest, Apple touch icon and notification icon use the new artwork. Website assets are release-versioned and the app icon filenames changed to avoid stale artwork.
- Removed all Focus task actions, Today shortcuts, timer strips, startup requests, JavaScript timers and the Stats time summary. Retired mutation endpoints return HTTP 410 `feature_removed`, including requests from older installed clients. Existing personal history remains readable and portable; no stored records are erased.
- Retained the phone Routines button, six accessible navigation links, Today progress, next-task View task action, overdue shortcut, empty/completed guidance and failed-load recovery.

Validation: **76 tests passed** and **six browser flows passed**: Today/navigation, planner, controls, extras, offline/reconnect and installed-client update. Checks visit every screen to verify that theme selection appears only in Settings, the new logo is shared, Focus controls/timers are absent, and no Focus API requests occur. Backend tests reject retired mutations and preserve read/export of legacy records. Theme changes through Settings persist after navigation/reload. Routine preview/apply, reminders, data transfer and backup flows pass; responsive checks cover 320–1920px, light/dark themes and 44px navigation targets. No unexpected page errors. Source previews use disposable sample data.

Port remains **8002**. Public login is reachable, but release rollout still needs ATS **Update now → Restart/Redeploy**, followed by **Update ready** after Sync shows **0 pending**. Installed home-screen icon refresh timing depends on the browser/OS; the website and manifest include the new artwork. No migration or account recreation is required.


## Task actions and task-first Today — 6 December 2026

User feedback: put Your schedule and completion count above the week dates, remove the “one step at a time” content, and improve Task options.

- Today starts with the schedule heading/count, seven-day selector, search/filters and task checklist. Progress and supporting widgets are beside the agenda on desktop and below it on phones/tablets. Removed the next-step card and the sidebar’s “One task at a time” promotional block.
- Replaced the Task options accordion with visible Edit and Move buttons plus a labeled ellipsis trigger. Secondary actions open a compact desktop dialog or phone bottom sheet: Reminders, History, Skip/Undo skip, and separately styled Remove. Missed tasks also offer Carry to today inside the sheet. Removal retains the existing occurrence/series confirmation and history preservation.
- Native modal semantics, explicit Tab/Shift+Tab loop, Escape, Close, backdrop dismissal and focus return are checked. Buttons keep at least 44px touch targets. Labels use textContent; existing task/version/offline APIs are unchanged.
- `.venv/bin/python -m pytest -q`: **76 passed**. JavaScript syntax checks passed for app.js and views.js.
- **Six browser flows passed**: smoke_today.py, smoke_browser.py, smoke_offline.py, smoke_extras.py, smoke_controls.py and smoke_update.py. New flow covers 320/390/760/768/1024/1365/1920 widths, action-sheet placement, keyboard containment/dismissal/focus return, failed history request recovery, reminders/history, skip/undo, carry, confirmed removal, shared Week/Month cards, task-first order, filtering, date retry and Settings-only themes. Existing flows cover weekday recurrence/editor scopes, complete/undo, movement/dragging, offline/reconnect/conflicts, reminders, transfer/backups, settings and installed-client upgrades. No browser page errors.
- Browser commands use the existing test-only environment: `FONTCONFIG_FILE=/tmp/cadence-browser-runtime/fonts.conf LD_LIBRARY_PATH=/tmp/cadence-browser-runtime/root/usr/lib/x86_64-linux-gnu PLAYWRIGHT_BROWSERS_PATH=/tmp/cadence-playwright PLAYWRIGHT_NODEJS_PATH=/usr/local/bin/node .venv/bin/python tests/smoke_today.py` (substitute the other five smoke filenames). Disposable accounts/databases only; all smoke servers stop afterward.
- Preview files: output/cadence-today-light-mobile.png, output/cadence-today-dark-mobile.png, output/cadence-task-actions-light-mobile.png, output/cadence-task-actions-dark-mobile.png, output/cadence-today-desktop.png and output/cadence-task-actions-desktop.png. Reviewed phone/desktop and both action-sheet themes.
- Public login now serves the preceding release asset version `8510f6eb13b8f7f5506f`, confirming that earlier branding rollout. This new source still needs ATS Update now → Restart/Redeploy; ATS administration is unavailable in this session. Release-specific asset URLs generate a fresh worker/shell version automatically. Installed clients accept Update ready after 0 pending. Port remains 8002; no migration or account recreation. Public login checks do not access private task data.


## Saved-changes panel — 6 December 2026

The latest phone screenshot shows a synced message alongside an unconditional Sign in again link and cramped inline controls. The screenshot does not establish session expiry.

- Replaced the generic warning with state-specific saved, pending, offline, syncing, expired-session, server-error and conflict summaries. A successful exchange with unresolved operations never displays All changes saved. Last checked is shown separately from pending work.
- Sign in to sync appears only after an authenticated request returns HTTP 401. Ordinary successful syncs hide it. Retry and syncing states keep pending work in IndexedDB. Sync failures from task actions also update the panel.
- Phones use a bottom sheet with separated 44px controls; desktop uses a compact dialog. Added an accessible title/description, status feedback and explicit Done/Close actions. Escape returns focus to the Sync trigger.
- Validation: **76 pytest checks passed**, JavaScript syntax checks passed. **Three browser flows passed**: smoke_sync.py, smoke_offline.py and smoke_update.py. Sync checks cover 320/390/760/768/1365/1920px in light/dark, saved empty state, offline changes, HTTP 401, HTTP 500, busy feedback, retry, preserved outbox, conflict presentation and explicit resolution. Existing checks confirm offline reload/replay and installed-client cache upgrades. All test data is disposable; no production task data accessed.
- Reviewed previews: output/cadence-sync-dark-phone.png, output/cadence-sync-light-phone.png, output/cadence-sync-desktop.png, output/cadence-sync-expired-phone.png and output/cadence-sync-conflict-phone.png.
- Public login currently uses asset version fde88e197acb6e08bc19, confirming the preceding task-controls/Today release reached the server. This new sync-panel release requires ATS Update now → Restart/Redeploy, then Update ready when pending work is synced. ATS administration remains unavailable here. Port remains 8002; no migration or account recreation.

## Daily reflection redesign — 6 December 2026

Requested improvement: make Daily reflection on Today easier to use on phones and desktop.

- Replaced the cramped accordion with a dated journal card, note preview, Saved/Unsaved/No note status and a clear Write/Edit reflection action.
- The editor is a spacious desktop dialog and phone bottom sheet, with a labeled note field, short writing prompt, character count and separate Done/Save actions. Optional rest-day controls have their own disclosure and save feedback.
- Failed/offline saves keep the draft in the open page and show an inline error. Drafts remain separate when changing dates or closing/reopening the editor. They are kept in memory until saved; navigating away or reloading discards unsaved reflection drafts. Reflection saves require a network connection and are not added to the task outbox.
- Save uses the version originally loaded for that date. Another-device updates display both notes and explicit Use saved note / Save my version choices. Fixed the dated review/rest API's SQLite-row conflict serialization so stale writes return JSON HTTP 409 and preserve the latest note.
- Verification: **78 pytest tests passed**. **Five browser flows passed**: smoke_reflection.py, smoke_browser.py, smoke_extras.py, smoke_offline.py and smoke_update.py. Reflection coverage includes 320/390/760/768/1365/1920px in light/dark, 44px controls, keyboard focus/Escape return, save/reload, rejected-save retry, conflict compare and both choices, rest-day set/remove, date isolation and offline retry. Existing flows cover scheduling, task actions, data transfer, reminders, offline replay and installed-client cache upgrades. No unexpected page errors. All accounts/databases were disposable; test servers stop afterward.
- Browser command: `FONTCONFIG_FILE=/tmp/cadence-browser-runtime/fonts.conf LD_LIBRARY_PATH=/tmp/cadence-browser-runtime/root/usr/lib/x86_64-linux-gnu PLAYWRIGHT_BROWSERS_PATH=/tmp/cadence-playwright PLAYWRIGHT_NODEJS_PATH=/usr/local/bin/node .venv/bin/python tests/smoke_reflection.py` (substitute the other smoke filenames).
- Reviewed previews: output/cadence-reflection-card-phone.png, output/cadence-reflection-light-phone.png, output/cadence-reflection-dark-phone.png and output/cadence-reflection-light-desktop.png. Existing release asset hashing includes the new module and dialog automatically.
- ATS rollout remains an operator action: Update now → Restart/Redeploy, then Update ready after pending task changes sync. Port remains **8002**; no migration or account recreation. The source release does not establish production rollout or physical-phone keyboard behavior. No automatic monitoring is scheduled.

## Repeating tasks on Routines — 2026-12-06

Routines now lists the existing non-archived task definitions whose repeat rule is not `none`. It reads every paginated task definition, independent of today's date or the optional organizing cadence label. Daily, chosen-weekday, weekly, every-N-day and monthly rules all appear once, including future and ended rules with dates. One-off tasks stay in the dated planner. No migration or history rewrite is required.

Each routine shows its schedule, due time, estimate and notes, with search, refresh, retry feedback and direct series editing through the existing versioned task API. Add routine defaults to daily repetition; changing a routine to Does not repeat removes it from this list. Completed/touched history remains protected by the existing series editor. Template packs remain under a separate Task templates disclosure, retaining preview/apply/edit behavior. Loaded definitions remain viewable offline and queued rule changes appear in the list.

Validation:
- `.venv/bin/python -m pytest -q`: **78 passed**.
- `tests/smoke_routines.py`: passed with 201 one-off definitions plus eight repeating definitions, including a forced second-page routine; all repeat kinds, exclusion based on actual rule, future/ended dates, read-only listing, series edits with an unchanged completed occurrence, future effective date, create/convert-to-one-off, search, offline listing, failed load and retry.
- Existing `smoke_browser.py`, `smoke_extras.py`, `smoke_offline.py` and `smoke_update.py`: **all passed**, covering weekday selection, complete/undo, series edits, planner navigation, template preview/apply/edit, reminders, data transfer/backups, queued offline work/reconnect and installed-client cache updates.
- Light/dark layouts at 320, 390, 768, 1365 and 1920px have no horizontal overflow; routine edit controls are at least 44px high. Phone/desktop screenshots visually inspected. No page errors.
- Changed JavaScript passes `node --check`; `git diff --check` passes. Browser runs use the test-only runtime paths documented above and disposable accounts/databases, stopping local servers afterward.

Asset version: `78b3b2180c2d642f55a6`. Public login returned HTTP 200 and still serves reflection version `be9fd5ce10c42c54504c`; the Routines release needs ATS Update now → Restart/Redeploy, then installed clients accept Update ready after syncing pending work. Port remains **8002**. No ATS administration capability is available in this run; production rollout is unverified.


## 6 December 2026 — Rename Routines to Tasks

- Phone/desktop navigation, initial server-rendered and JavaScript page headings, add/edit actions, search, counts, empty/loading/error states, Today links and Settings now say Tasks. Task packs use template wording.
- The existing `/routines` URL, DOM identifiers, API contracts, repeating-only list, schedule defaults, personal titles and completion history remain unchanged. Asset version advances automatically because template and JavaScript content are included in its hash; no migration is required.
- `.venv/bin/python -m pytest -q`: **78 passed**. Updated existing `tests/smoke_routines.py` and `tests/smoke_extras.py` selectors to match the labels.
- Three browser flows passed: `smoke_routines.py`, `smoke_extras.py`, `smoke_update.py`. Verified the active Tasks navigation and headings, add/edit, every repeat kind, pagination, one-off exclusion, completed-history preservation, search, offline/error/retry, templates, installed-client upgrades, and light/dark layouts from 320 to 1920px. No page errors or horizontal overflow. Phone light and desktop dark screenshots visually inspected.
- Browser commands use the existing test-only environment recorded above. JavaScript syntax and `git diff --check` pass. All test servers stopped after their flows.
- Port remains **8002**. ATS must load this release with Update now and Restart/Redeploy; installed clients accept Update ready after pending work syncs. Production rollout remains unverified from this runtime.


## Visible logout — 2026-12-06

- Added a labeled Log out button to the shared phone header and desktop sidebar on Today, Week, Month, Stats, Tasks and Settings. The Account tab also uses Log out. Both controls use the existing CSRF-protected session revocation, pending-operation guard and explicit personal IndexedDB cleanup.
- A real Chromium test reproduced a stall after the old logout response requested browser-wide storage deletion while the application held an open IndexedDB connection. The response now clears the browser cache; the existing client cleanup clears all three personal stores before redirecting to login. Server-side session revocation and cookie removal are preserved.
- `.venv/bin/python -m pytest -q`: **78 passed**. JavaScript syntax, whitespace and no-f-string checks pass.
- `tests/smoke_logout.py`: passed all six pages at 320, 390, 768, 1365 and 1920px in both themes, visible 44px controls, no header overlap or horizontal overflow, pending offline-action protection, failed logout and retry, keyboard activation, login redirect, empty personal stores, revoked-session API rejection, and the desktop Account button. No page errors.
- `tests/smoke_update.py`: passed stale-cache upgrade, worker activation and offline layout. Browser commands use the existing runtime variables documented above, including `PLAYWRIGHT_BROWSERS_PATH=/tmp/cadence-playwright`. Tests use disposable accounts/databases and stop their local servers.
- Phone and desktop screenshots visually reviewed. Public login returned HTTP 200 and asset version `29bc36890eedd5e6772b` before publication, confirming the previous Tasks rename is live. This logout release still requires ATS Update now → Restart/Redeploy, then Update ready after pending work syncs. ATS administration is unavailable here; production logout remains unverified. Port remains 8002; no migration or account recreation.

## Settings-only logout — 6 December 2026

- Removed Log out from the shared phone header and desktop sidebar. Settings → Account retains the existing guarded Log out action. Removed the unused header-button styling.
- `.venv/bin/python -m pytest -q`: **78 passed**.
- `tests/smoke_logout.py`: passed on all six app pages at 320, 390, 768, 1365 and 1920px in light/dark themes. No header/sidebar logout or visible logout outside Settings → Account; Account logout remains at least 44px tall. Phone and desktop Settings navigation, pending-outbox protection, failed request/retry, keyboard logout, personal-store cleanup, session revocation and login redirect passed. No page errors or horizontal overflow. Screenshots visually reviewed.
- `tests/smoke_update.py`: passed stale-cache upgrade, worker activation and offline layout. Use the previously documented browser runtime environment. Disposable accounts/databases only; local smoke servers shut down.
- Public login returned HTTP 200 with asset version `f595b79ed61ad98ce359` before publication. ATS administration is unavailable here, so production rollout of this change is unverified. Load the release using ATS **Update now → Restart/Redeploy**, then accept **Update ready** after pending work syncs. Port remains **8002**; no migration or account recreation.
