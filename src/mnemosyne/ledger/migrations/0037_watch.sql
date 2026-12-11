-- The source watch (watch.py, docs/design/source-watch.md; metis D-024): what each watched source or fact last
-- looked like, what changed, and Aman's decision on each card a change touches.

-- One row per source or fact key in config/watch.yaml. version: the version held now (the baseline until a change
-- is seen). checked_at: the last poll (or, for a reminder or fact, the last recheck). failures: in a row.
CREATE TABLE watch_state (
  key            TEXT PRIMARY KEY,
  version        TEXT,
  etag           TEXT,
  last_modified  TEXT,
  checked_at     TEXT,
  ok_at          TEXT,
  failures       INTEGER NOT NULL DEFAULT 0,
  error          TEXT
);

-- kind: change (a source's version moved) | due (a reminder or fact came due) | test (the Telegram test).
-- sections_json: the changed sections, when the detector knows them ([] = the whole document).
-- detail_json: what the detector saw (new documents, links, names of sections). kept: where the new copy went.
-- cards_listed: 1 once the cards it touches are in watch_review (anki-core may be down when it's raised).
-- status: open until every card is decided (a change) or it's marked rechecked (due).
CREATE TABLE watch_event (
  id             INTEGER PRIMARY KEY,
  key            TEXT NOT NULL,
  kind           TEXT NOT NULL CHECK (kind IN ('change', 'due', 'test')),
  name           TEXT NOT NULL,
  old_version    TEXT,
  new_version    TEXT,
  sections_json  TEXT NOT NULL DEFAULT '[]',
  detail_json    TEXT NOT NULL DEFAULT '{}',
  kept           TEXT,
  cards_listed   INTEGER NOT NULL DEFAULT 0,
  detected_at    TEXT NOT NULL,
  notified_at    TEXT,
  message_ref    TEXT,
  status         TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'closed')),
  closed_at      TEXT
);
CREATE INDEX watch_event_open ON watch_event (status, key);

-- A card a change (or a due fact) touches, and Aman's verdict: kept (still true), edited (rewritten in place),
-- retired (tagged watch::retired; he suspends on Desktop).
CREATE TABLE watch_review (
  id             INTEGER PRIMARY KEY,
  event_id       INTEGER NOT NULL REFERENCES watch_event (id),
  note_id        INTEGER NOT NULL,
  mnemosyne_id   TEXT,
  note_type      TEXT NOT NULL,
  deck           TEXT NOT NULL,
  fields_json    TEXT NOT NULL,
  tags_json      TEXT NOT NULL,
  matched        TEXT NOT NULL,
  status         TEXT NOT NULL DEFAULT 'proposed' CHECK (status IN ('proposed', 'kept', 'edited', 'retired')),
  decided_at     TEXT,
  decided_by     TEXT,
  note           TEXT,
  UNIQUE (event_id, note_id)
);
