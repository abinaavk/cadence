# Cadence API v1

All personal-data routes require the single user's session. Requests and responses are JSON. Individual results use `{ "data": ... }`. Collections include `meta.cursor` and `meta.has_more`; request `limit` (1–200, default 100) and an optional cursor. Errors use `{ "error": { "code", "message", "fields" } }` with HTTP 400/401/403/404/409/429 as appropriate. Response caches are disabled for personal data.

## Authentication and writes

Call `GET /api/v1/auth/csrf` first, keeping the returned cookies. Send its `data.csrf_token` in `X-CSRF-Token` on every write, including login. Login returns a rotated token; password changes rotate again. CSRF and session cookies are HttpOnly, SameSite Strict, and Secure by default. A bootstrap call reuses the current token, so ordinary tabs do not invalidate each other.

POST `/auth/login` takes `name` and `password`. After five failures per client address, login is blocked until the current 15-minute window ends. The database stores token and CSRF hashes, not raw credentials. Sessions expire after seven days; anonymous login tokens expire after 20 minutes. By default client addresses come from the direct server connection. The documented deployment optionally trusts exactly one local proxy that replaces forwarded headers.

Existing-item writes require integer `base_ver`. A stale version returns 409 and the current entity in `error.fields.current`. Retrying a completion or skip that already has the desired state is safe and does not duplicate history. Clients may include a string `op_id` (1–80 characters) for history correlation. Persistent operation replay/deduplication is available through `/sync`; core POST task creation must not be blindly retried after an ambiguous response.

## Implemented routes

| Methods | Path below `/api/v1` | Body / purpose |
| --- | --- | --- |
| GET | `/health` | Public minimal liveness |
| GET | `/auth/csrf` | Bootstrap/refresh CSRF |
| POST | `/auth/login` | `name`, `password` |
| POST | `/auth/logout` | Revoke this session; clear site data |
| GET | `/auth/me` | Current account |
| PUT | `/auth/password` | `current_password`, `new_password`; revokes other sessions |
| GET, PATCH | `/settings` | PATCH `base_ver`, `theme` (`system/light/dark`) |
| GET, POST | `/categories` | POST `name`, optional hex `color`, `pos` |
| PATCH, DELETE | `/categories/{id}` | Versioned change/archive; definitions are unassigned, historical labels retained |
| GET, POST | `/tasks` | Definitions; POST example below |
| GET, PATCH, DELETE | `/tasks/{id}` | PATCH requires `effective_date`; DELETE archives |
| GET, POST | `/tasks/{id}/subtasks` | POST `base_ver` of task, `title`, optional `pos` |
| PATCH, DELETE | `/subtasks/{id}` | Subtask `base_ver`, optional `title`, `pos` |
| POST | `/occurrences/ensure` | `from`, `to` local dates, at most 366 days |
| GET | `/occurrences` | Required `from`, `to`; optional `overdue=1` includes older pending work |
| GET, PATCH, DELETE | `/occurrences/{id}` | Read, edit this snapshot, cancel |
| PUT, DELETE | `/occurrences/{id}/completion` | Complete / undo completion |
| PUT, DELETE | `/occurrences/{id}/skip` | Skip / undo; optional `reason` |
| PUT | `/occurrences/{id}/schedule` | `plan_date`, optional `due_time`, `mode` (`carry/reschedule`), `reason` |
| PUT, DELETE | `/occurrence-subtasks/{id}/completion` | Check/uncheck snapshot checklist |
| GET | `/occurrences/{id}/history` | Ordered append-only change events |

Task/occurrence collections accept `q`, `category`, `priority`. Definitions also accept `cadence`; occurrences accept `status`. Search is a case-insensitive literal title/notes substring. Cancelled occurrences are excluded unless explicitly requested with `status=cancelled`.

## Create a task on Monday and Wednesday only

```json
{
  "title": "Physics revision",
  "notes": "Review this week's chapters",
  "cadence": "week",
  "priority": "high",
  "due_time": "18:00",
  "est_min": 25,
  "missed_policy": "ask",
  "subtasks": ["Read notes", "Practice questions"],
  "rule": {
    "kind": "weekdays",
    "anchor_date": "2026-12-07",
    "weekdays": 5
  }
}
```

`weekdays` is a Monday-first seven-bit mask: Mon=1, Tue=2, Wed=4, Thu=8, Fri=16, Sat=32, Sun=64. Mon + Wed is 5. Zero is invalid. `weekly` accepts one bit, `weekdays` accepts any nonempty combination. The editor exposes labeled toggle buttons, so the person using the app never needs to see a bit mask.

Other rules: `none`, `daily`, `interval` with `step_days` (1–365), `monthly` with `month_day` (1–31). `anchor_date` defaults to India's current day; optional `end_date` is inclusive. When changing the rule, supply a complete rule object; unrelated repeat fields must be omitted or null. When no `rule` is supplied on PATCH, the current rule is retained. `cadence` organizes the task; the rule determines actual dates.

Definition PATCH accepts task fields, optional complete rule, optional full list of subtask titles, and `effective_date`. Older snapshots and touched occurrences remain unchanged. Occurrence PATCH accepts `title`, `notes`, `priority`, `due_time`, `est_min`; recurrence is changed through the task definition. Category selection is changed at definition level. Dates use `YYYY-MM-DD`, times use `HH:MM`, and null clears optional time/estimate/category.

All writes run in a short SQLite transaction, including version checks and event appends. `rules.effective_date` prevents regeneration under a new rule before its approved change boundary. Events have an internal monotonic `seq` in addition to UUID `id` so simultaneous or fixed-clock events remain ordered. These are supporting details of the approved history/version model.

## Planner views and statistics

All GETs remain read-only. Call `POST /occurrences/ensure` before a new planner range. Responses use `{ "data": ... }`.

| Method | Path | Result |
| --- | --- | --- |
| GET | `/views/today?date=YYYY-MM-DD` | Ordered timeline groups, active-task progress (skips excluded), and overdue work for the actual current day |
| GET | `/views/week?start=YYYY-MM-DD` | Normalizes start to Monday, seven day groups with tasks/counts/planned minutes |
| GET | `/views/month?month=YYYY-MM` | Monday offset, calendar cells with original-date counts/rates, future flags and summary |
| GET | `/stats?from=YYYY-MM-DD&to=YYYY-MM-DD` | Original-date counts/rates, late completions, daily/current/best and per-task streaks, category sample counts, tied best/worst dates |

Views accept literal title/notes search `q`, `category`, `priority` and `status`. The Stats UI exposes category plus a date range, bounded to 366 days. No-obligation days return `rate: null`; skips remain in the denominator. Streaks are explicitly scoped to the requested range and ignore unscheduled dates; an incomplete current day can still be finished and does not break the streak until that day closes. Future dates do not affect streaks or best/worst rankings. Declared rest days are neutral and remain visible.

`GET /occurrences?from=...&to=...&attribution=original` selects by the immutable original date instead of the current planned date. The Month and Stats historical day details use this mode, so moving a task does not hide the obligation from its heatmap cell or statistical drill-down. Without this flag, occurrence lists still use the planned date.

Security behavior follows [Flask security guidance](https://flask.palletsprojects.com/en/stable/web-security/) and [Werkzeug password hashing](https://werkzeug.palletsprojects.com/en/stable/utils/#werkzeug.security.generate_password_hash). Production hashing is explicitly pinned to `scrypt:32768:8:1`; test fixtures use a faster isolated setting.

## Devices and offline replay

All paths in this section are below `/api/v1` and require authentication and CSRF for writes.

| Methods | Path | Contract |
| --- | --- | --- |
| GET, POST | `/devices` | POST optional UUID `id`, `name`; register/update this browser |
| DELETE | `/devices/{id}` | Revoke device and disable its subscriptions |
| POST | `/sync` | `device_id`, `epoch`, integer `cursor`, ordered `operations` (max 100) |
| GET | `/push/key` | Public VAPID key and configuration availability |
| POST | `/push/subscriptions` | `device_id`, browser subscription `endpoint`, `keys` |
| DELETE | `/push/subscriptions/{id}` | Disable subscription |
| POST | `/push/test` | `device_id`; one test per minute per subscription |
| GET, POST | `/tasks/{id}/reminders` | POST `lead_min` (0–10080), optional `local_time`, `enabled` |
| PATCH, DELETE | `/reminders/{id}` | `base_ver`, versioned reminder changes/removal |

Each sync operation is `{id, path, method, body}`. `id` is a stable client mutation UUID; `path` omits `/api/v1`. Supported offline operations: create task; edit/archive definition; edit/cancel occurrence; complete/undo; skip/undo; move; checklist completion. Each operation commits its state, history, trigger-generated change feed and saved result together. Same ID/content/device returns its previous result; changed content or a different device using that ID is rejected. A conflict/rejection leaves later operations waiting. Resolve the first conflict explicitly before replaying later actions. A 401 rejects replay without consuming the client's pending work.

Example operation:

```json
{"id":"client-generated-uuid","path":"/occurrences/occurrence-id/completion","method":"PUT","body":{"base_ver":1}}
```

The result includes `results` (`applied`, `conflict`, `rejected`, `waiting`), `changes`, `epoch`, `cursor`, `has_more`, `rebootstrap`. Pages contain at most 500 changes. The client keeps its outbox when an epoch/cursor expires, refreshes loaded data and starts at cursor 0. Change-feed rows include entity versions and deletion/cancellation tombstones. `prune-sync` retains 30 days of feed, while operation IDs and entity/history tombstones remain indefinitely in this version.

The browser routes ordinary task mutations through sync even online, avoiding ambiguous duplicate creation. Direct REST task POST remains a one-shot endpoint; clients needing retry safety must use `/sync`. Settings, category creation, reminders, templates, focus and transfer need a connection. Their GET data may be available as a previously loaded snapshot. The service worker caches the public shell and static assets only; IndexedDB holds intentional personal offline data. Loaded ranges plus a rolling seven-day Today horizon are saved. New offline tasks show their start-date placeholder, with further recurrence pending server validation. Loaded ordinary task edits and movement work offline. Month/Stats show a labeled last-loaded snapshot offline, refreshing after sync. Uncached history/ranges report unavailable. Login expiry preserves pending actions; logout is refused while there are unresolved/pending actions, then clears personal storage.

`PATCH /settings` additionally accepts paired `quiet_start` / `quiet_end` times or nulls. Quiet hours defer reminders to the end of the quiet window. A separate worker materializes a short horizon, leases jobs, cancels stale jobs, retries transient failures at most five attempts, and disables expired subscriptions. Stable notification tags reduce duplicate display after a crash. Push is best effort. Browser opt-in is required; the UI provides due/overdue information regardless of push availability. See [PushManager subscription requirements](https://developer.mozilla.org/en-US/docs/Web/API/PushManager/subscribe) and the [pinned Python transport](https://pypi.org/project/pywebpush/2.5.0/).

## Routines, focus and daily extras

| Methods | Path | Contract |
| --- | --- | --- |
| POST | `/quick-add/parse` | `text`; returns an editable task preview and ambiguity warnings; creates nothing |
| GET, POST | `/templates` | Name/notes and `items: [{task, day_offset}]`, 1–50 items |
| GET, PATCH, DELETE | `/templates/{id}` | Versioned edit/archive |
| POST | `/templates/seed` | Explicitly add three editable examples, without scheduling tasks |
| POST | `/templates/{id}/preview` | `start_date`; dated task preview and template version |
| POST | `/templates/{id}/apply` | `start_date`, `base_ver`, stable `op_id`; atomic, retry-safe creation |
| GET, POST | `/focus/sessions` | POST `oid`, `goal_sec` (60–86400, default 1500), stable `op_id` |
| GET | `/focus/sessions/{id}` | Server state, `actual_sec`, `server_time` |
| POST | `/focus/sessions/{id}/events` | `kind` pause/resume/stop/cancel, `base_ver`, stable `op_id` |
| GET, POST | `/countdowns` | `title`, `target_date`, optional `target_time`, `cat_id` |
| PATCH, DELETE | `/countdowns/{id}` | Versioned edit/remove |
| GET, PUT | `/reviews/{date}` | `note`, optional `mood`; `base_ver` when an existing row is present |
| GET, PUT, DELETE | `/rest-days/{date}` | `reason`, `base_ver` when an existing row is present |

Focus uses the server clock and accumulates only running intervals. Only one running/paused session may exist. Reload/navigation recovers it; elapsed values never become negative if the server clock moves backward. Browser clock changes do not submit additional actual time. Stats report logged focus seconds for sessions started in the selected India-local date range; category filters apply to obligation metrics, while this focus total covers the range across categories.

A declared rest day is neutral for daily and task streaks, without removing obligations or improving their completion rate. Month cells show Rest explicitly. Review/rest writes update a unique owner/date row. A date-only countdown returns days remaining; a timeful countdown also returns seconds remaining in Asia/Kolkata.

## Portable data and database backups

| Methods | Path | Contract |
| --- | --- | --- |
| GET | `/export?format=json|csv` | Consistent portable snapshot with attachment headers |
| POST | `/imports/preview` | `format`, UTF-8 `content` string, at most 12 MB / 50,000 records |
| POST | `/imports/{id}/commit` | `confirm_replace: true`, stable `op_id`; automatic backup before atomic replacement |
| GET, POST | `/backups` | List/create consistent SQLite snapshots, checksum/integrity verified |
| POST | `/backups/{id}/unlock` | Password confirmation; grants this session a five-minute download window |
| GET | `/backups/{id}/download` | Authenticated, recently confirmed snapshot download |

JSON is `{format: "cadence", version: 1, tables: {...}}`. It includes categories, definitions/rules/checklists, occurrence/checklist snapshots and ordered history, settings, templates/items/applications, focus sessions/events, countdowns, reviews, rest days and task reminder rules. Credentials, sessions, push endpoints/keys, devices, sync operations/feed, imports and backup bookkeeping are excluded. Running focus is exported as a paused snapshot with actual time captured. Event UUIDs/order are preserved; the internal database sequence may be reassigned on import.

CSV columns are **row_type,id,title,payload**. `row_type` names a supported table, `id` matches the record, `title` is a human-readable formula-neutralized display cell, and `payload` holds the authoritative JSON object. Supported row types cover categories/tasks/rules/subtasks/occurrences/occ_subtasks/events/focus_sessions/focus_events/countdowns/reviews/rest_days. Formula-like display cells receive an apostrophe; payloads are parsed as data and never evaluated. CSV preserves that documented subset, keeps existing settings/templates and omits/removes task reminder rules; the preview lists these omissions. JSON is preferable for a full portable round trip.

Imports remap owner IDs to the signed-in single account and validate in a separate full-schema SQLite database. Unknown tables/fields, invalid values or broken references are rejected before live writes. Commit replaces the reviewed sections, preserves authentication/push credentials, clears stale push jobs and changes the sync epoch. Any personal-data change after preview makes that preview stale. A fresh preview is then required. Active timers should be paused before transfer. Browser imports require no pending task outbox. Database restore is a separate offline CLI operation, described in [deployment instructions](deploy.md); there is no public restore endpoint.
