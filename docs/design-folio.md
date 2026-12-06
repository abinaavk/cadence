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
