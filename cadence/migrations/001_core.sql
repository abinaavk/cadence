CREATE TABLE users (
 id TEXT PRIMARY KEY, slot INTEGER NOT NULL UNIQUE CHECK(slot=1),
 name TEXT NOT NULL UNIQUE, pw_hash TEXT NOT NULL, auth_ver INTEGER NOT NULL DEFAULT 1, ct TEXT NOT NULL
);
CREATE TABLE sessions (
 id TEXT PRIMARY KEY, uid TEXT REFERENCES users(id), token_hash TEXT NOT NULL UNIQUE,
 csrf_hash TEXT NOT NULL, auth_ver INTEGER, expires_at TEXT NOT NULL, last_seen_at TEXT NOT NULL
);
CREATE INDEX sessions_expiry ON sessions(expires_at);
CREATE TABLE login_attempts (key TEXT PRIMARY KEY, failures INTEGER NOT NULL, reset_at TEXT NOT NULL);
CREATE TABLE settings (
 uid TEXT PRIMARY KEY REFERENCES users(id), tz TEXT NOT NULL DEFAULT 'Asia/Kolkata',
 theme TEXT NOT NULL DEFAULT 'system' CHECK(theme IN ('system','light','dark')),
 week_start INTEGER NOT NULL DEFAULT 0, quiet_start TEXT, quiet_end TEXT,
 ver INTEGER NOT NULL DEFAULT 1, ct TEXT NOT NULL, ut TEXT NOT NULL, del_at TEXT
);
CREATE TABLE categories (
 id TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users(id), name TEXT NOT NULL, color TEXT NOT NULL,
 pos INTEGER NOT NULL DEFAULT 0, ver INTEGER NOT NULL DEFAULT 1, ct TEXT NOT NULL, ut TEXT NOT NULL, del_at TEXT
);
CREATE UNIQUE INDEX categories_name ON categories(uid,lower(name)) WHERE del_at IS NULL;
CREATE TABLE tasks (
 id TEXT PRIMARY KEY, uid TEXT NOT NULL REFERENCES users(id), cat_id TEXT REFERENCES categories(id),
 title TEXT NOT NULL CHECK(length(trim(title)) BETWEEN 1 AND 200), notes TEXT NOT NULL DEFAULT '',
 priority TEXT NOT NULL CHECK(priority IN ('low','normal','high')),
 cadence TEXT NOT NULL CHECK(cadence IN ('day','week','month','once')), due_time TEXT,
 est_min INTEGER CHECK(est_min>0), missed_policy TEXT NOT NULL CHECK(missed_policy IN ('ask','carry','skip')),
 archived_at TEXT, ver INTEGER NOT NULL DEFAULT 1, ct TEXT NOT NULL, ut TEXT NOT NULL, del_at TEXT
);
CREATE INDEX tasks_owner ON tasks(uid,archived_at,cat_id);
CREATE TABLE rules (
 id TEXT PRIMARY KEY, tid TEXT NOT NULL UNIQUE REFERENCES tasks(id),
 kind TEXT NOT NULL CHECK(kind IN ('none','daily','weekdays','interval','weekly','monthly')),
 anchor_date TEXT NOT NULL, effective_date TEXT NOT NULL, end_date TEXT,
 step_days INTEGER CHECK(step_days>0), weekdays INTEGER CHECK(weekdays BETWEEN 1 AND 127),
 month_day INTEGER CHECK(month_day BETWEEN 1 AND 31), sched_ver INTEGER NOT NULL DEFAULT 1,
 ver INTEGER NOT NULL DEFAULT 1, ct TEXT NOT NULL, ut TEXT NOT NULL, del_at TEXT
);
CREATE TABLE subtasks (
 id TEXT PRIMARY KEY, tid TEXT NOT NULL REFERENCES tasks(id), title TEXT NOT NULL,
 pos INTEGER NOT NULL, ver INTEGER NOT NULL DEFAULT 1, ct TEXT NOT NULL, ut TEXT NOT NULL, del_at TEXT
);
CREATE INDEX subtasks_parent ON subtasks(tid,pos);
CREATE TABLE occurrences (
 id TEXT PRIMARY KEY, tid TEXT NOT NULL REFERENCES tasks(id), rule_id TEXT NOT NULL REFERENCES rules(id),
 sched_ver INTEGER NOT NULL, orig_date TEXT NOT NULL, plan_date TEXT NOT NULL, due_time TEXT,
 title TEXT NOT NULL, notes TEXT NOT NULL, cat_id TEXT REFERENCES categories(id), cat_name TEXT, cat_color TEXT,
 priority TEXT NOT NULL, est_min INTEGER,
 status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','done','skipped','cancelled')),
 done_at TEXT, skip_reason TEXT, touched INTEGER NOT NULL DEFAULT 0,
 ver INTEGER NOT NULL DEFAULT 1, ct TEXT NOT NULL, ut TEXT NOT NULL, del_at TEXT,
 UNIQUE(tid,orig_date)
);
CREATE INDEX occurrences_planned ON occurrences(plan_date,status);
CREATE INDEX occurrences_original ON occurrences(orig_date,status);
CREATE TABLE occ_subtasks (
 id TEXT PRIMARY KEY, oid TEXT NOT NULL REFERENCES occurrences(id), src_id TEXT REFERENCES subtasks(id),
 title TEXT NOT NULL, pos INTEGER NOT NULL, done_at TEXT,
 ver INTEGER NOT NULL DEFAULT 1, ct TEXT NOT NULL, ut TEXT NOT NULL, del_at TEXT
);
CREATE INDEX occ_subtasks_parent ON occ_subtasks(oid,pos);
CREATE TABLE events (
 seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT NOT NULL UNIQUE, uid TEXT NOT NULL REFERENCES users(id), oid TEXT REFERENCES occurrences(id),
 kind TEXT NOT NULL, before_json TEXT, after_json TEXT, op_id TEXT, at TEXT NOT NULL
);
CREATE INDEX events_parent ON events(oid,seq);
