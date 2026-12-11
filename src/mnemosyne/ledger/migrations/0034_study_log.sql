-- The study zone's log (/study, Aman 2026-12-02): each focus session he runs, each block he skips, each miss he jots
-- down, against the Helios calendar block it belonged to. Claude reads it to reshuffle a plan that slipped.
CREATE TABLE study_log (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  block_id    TEXT,                       -- the Helios calendar event id; NULL for a free session
  course      TEXT,                       -- 'PHYS207'
  kind        TEXT NOT NULL,              -- session | skip | miss | note
  started_at  TEXT,
  minutes     REAL NOT NULL DEFAULT 0,
  status      TEXT,                       -- done | partial | skipped
  score       TEXT,                       -- a practice score as he typed it ('41/50')
  note        TEXT NOT NULL DEFAULT '',
  created_at  TEXT NOT NULL
);
CREATE INDEX study_log_course ON study_log (course, created_at);
