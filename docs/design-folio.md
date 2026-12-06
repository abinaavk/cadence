# Folio-inspired interface refresh

The user requested this refresh on 6 December 2026 after finding the initial UI difficult to use. This replaces the earlier warm cream concept while keeping the approved Flask/Jinja/vanilla JS architecture, API, schedules and account model.

## Source examined

Repository: https://github.com/abinaavk/folio-finance/tree/7fa6742a47348c52fe186ac85025f1449f76dcb7

Read `src/styles.css`, `src/main.jsx`, `src/App.jsx` and `src/ui.jsx` directly through the connected repository. Folio uses `@fontsource-variable/dm-sans`, a 232px white sidebar, sage actions, soft green panels, quiet borders, 15px card corners, outlined icons and brief 150–180ms interaction transitions.

| Token | Light | Dark |
| --- | --- | --- |
| Background | #f7f8f5 | #171c18 |
| Surface | #ffffff | #1e2520 |
| Text | #283229 | #e1e7dd |
| Accent | #527e60 | #a1c5a1 |
| Soft accent | #eaf0e5 | #2c3b2d |
| Border | #e6e9e1 | #323b31 |

Cadence uses DM Sans with an included OFL license and self-hosted Latin variable WOFF2 from Fontsource 5.2.8. Secondary text is deliberately stronger (#626e60 light / #a1ae9b dark) than Folio's small muted captions for readability. Normal controls retain 44px touch targets. No external font request is required, including offline.

## Usability changes

- Compact headings and progress card bring actual tasks closer to the top.
- Remaining tasks, scheduled minutes and overdue count summarize the selected date and filters using actual API data. Overdue means tasks scheduled before that date, matching the existing Today grouping.
- Date and search stay visible. Optional category/priority/status filters open on request.
- Individual cards have visible Edit and Focus actions. Less common actions live under Task options; notes and checklists expand on request.
- Add task starts with title, time, priority, date and repetition. Optional notes, categories, estimates and advanced schedule fields are grouped in expandable sections.
- The alarm-style Mon–Sun selection remains unchanged, with explicit occurrence/series editing.
- Desktop navigation adds a direct Routines link. Mobile keeps Today, Week, Month, Stats and More with safe-area spacing.
- Empty days offer a direct Add your first task action. Light/dark styles cover login, planner, dialogs, stats and extras. Reduced motion remains supported.
- Service-worker cache version is advanced so installed clients can receive the updated shell and font through the existing Update ready flow.

No schema migration or database/account recreation is required for this refresh. ATS must load the published release; screenshots from the disposable local account do not establish a live deployment update.


## Desktop and mobile redesign — 6 December 2026

The user rejected the first refresh as insufficiently usable. This pass applies the public [frontend-design skill](https://github.com/anthropics/skills/blob/main/skills/frontend-design/SKILL.md), read directly before implementation. The subject is the daily task agenda, so the design emphasizes dated work and completion rather than a stack of summary cards. The existing approved application architecture and features remain the basis of this redesign.

Design tokens: background `#f6f7f4`, paper `#ffffff`, text `#26382d`, muted text `#67756a`, sage `#42694f`, soft sage `#edf2e9`. DM Sans remains the shared Folio typeface. Dark mode uses a forest background, legible pale text and a lighter sage action color. Titles are left aligned, with distinct sizes for page, agenda, section and task hierarchy.

Desktop layout:

```text
Sidebar | Today / date                         Add task
        | Mon Tue Wed Thu Fri Sat Sun
        | Agenda and search       | Daily progress
        | Morning tasks           | Routine shortcut
        | Afternoon tasks         | Quick add
        | Evening tasks           | Reflection (collapsed)
```

Mobile layout:

```text
Brand / account
Today / date                 Add task
Mon Tue Wed Thu Fri Sat Sun
Agenda / completed count
Search / date / filters
Tasks grouped by time of day
Compact progress / supporting tools
Today   Week   Month   Stats   More
```

The shared first refresh placed four summary widgets and sync controls above the agenda. This pass replaces that hierarchy with a seven-day date strip, a primary agenda and a secondary desktop column. Mobile presents tasks first and uses an independent compact support layout; it is not a scaled desktop grid. Empty days provide both a task action and a routine link. Full-height mobile task editing retains alarm-style weekday toggles and visible Save/Cancel actions. The seven-day strip preserves keyboard focus and dispatches the same date-change event as the date input, including review/rest-day refresh. Reflection is collapsed until requested. Notification text does not intercept taps, and document scroll padding protects controls from the fixed mobile navigation. Routines and Settings use full-width content within the same shell. Week, Month, Stats, Login, dialogs and extras share the revised token system and responsive controls.

Self-critique removed decorative eyebrows, repeated summary cards and the always-open reflection form. Screenshot review was performed on populated/empty mobile views, desktop, dark mode and the task editor. The automated planner checks cover widths 320, 390, 768, 1024, 1365 and 1920; completion/undo, recurrence, movement, day selection, date-specific notes and keyboard focus were exercised. Separate real-browser offline and extras flows check the service worker and critical interactions. These are local disposable-account results, not production acceptance.

Cache version is `cadence-shell-v6`. Port stays 8002. ATS must update and restart the app, then installed clients can accept Update ready after syncing pending work. No data migration or account recreation is required. Production rollout and user review remain distinct from local browser evidence.


## Button and settings usability — 6 December 2026

Addressed all five Chrome screenshots from the user. Form buttons without an explicit type were receiving secondary styling; each submit is now explicit and receives the primary sage treatment. Secondary controls and download links share 44px targets, consistent corners, spacing and visible focus. Destructive controls use a distinct treatment. The theme action uses an outlined icon and announces which theme it will select.

Settings is divided into General, Reminders, Your data, Account and Help. All five sections are visible on mobile, with a vertical section list on desktop. Tabs support arrow keys, Home/End, selected state and URL restoration. Appearance, countdowns, export/import, backups, passwords, device management and help remain available. Export links now use large format cards; devices have separate names, last-active details and a current-browser label. The current browser is signed out through Account; other devices can be disconnected individually.

Reminder controls reflect browser support, permission, server configuration and this browser's subscription. Test remains unavailable until subscribed; Turn off appears only for a local subscription. Quiet hours validate paired values and announce their own save result. Async extras/settings actions show Working…, prevent duplicate taps, retain their icons and recover after failures. Failed saves retain input and show an inline error where provided.

Stats uses one filter panel with category, From/To and a primary Show stats action. 7-day, 30-day and current-month presets update the actual API range. Custom date edits clear the preset selection; reversed dates show an inline error. Small phones stack date fields to preserve complete date controls. Inputs use at least 16px text on mobile to avoid browser zoom on focus.

The existing content-versioned asset mechanism includes the new controls module and settings partial, so a deployed release updates its CSS, modules and offline shell together. Port stays 8002; no database migration or account recreation is required. ATS deployment remains an operator action. Local previews and browser checks use disposable accounts and do not establish production rollout.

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
