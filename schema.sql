-- Presentation Portal — D1 (SQLite) schema.
-- Job state and the full operator<->uploader conversation live here.

CREATE TABLE IF NOT EXISTS jobs (
  id             TEXT PRIMARY KEY,
  created_at     TEXT NOT NULL,
  title          TEXT NOT NULL,
  source_name    TEXT,               -- original uploaded filename
  source_key     TEXT,               -- R2 object key or Drive file id
  source_backend TEXT,               -- 'r2' | 'drive'
  audience       TEXT,
  slide_count    TEXT,
  tone           TEXT,
  notes          TEXT,
  status         TEXT NOT NULL DEFAULT 'uploaded',
  needs_info     INTEGER NOT NULL DEFAULT 0,
  result_url     TEXT,
  result_note    TEXT
);

-- Six named stages per job; advance by setting `at`. Never timed/faked.
CREATE TABLE IF NOT EXISTS stages (
  job_id  TEXT NOT NULL,
  ord     INTEGER NOT NULL,
  key     TEXT NOT NULL,
  label   TEXT NOT NULL,
  at      TEXT,                       -- null = pending
  PRIMARY KEY (job_id, key)
);

CREATE TABLE IF NOT EXISTS messages (
  id      INTEGER PRIMARY KEY AUTOINCREMENT,
  job_id  TEXT NOT NULL,
  sender  TEXT NOT NULL,              -- 'operator' | 'uploader'
  text    TEXT NOT NULL,
  at      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_stages_job   ON stages(job_id, ord);
CREATE INDEX IF NOT EXISTS idx_messages_job ON messages(job_id, id);
CREATE INDEX IF NOT EXISTS idx_jobs_created ON jobs(created_at);
