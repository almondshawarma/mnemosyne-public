-- Guides (Aman, 2026-11-15): an understanding-shaped document Claude writes for a topic (the mnemosyne-guide skill),
-- filed in Paperless as an AI document, with a deck of filtered sections under ~Guide::<deck> mapped to its parts.
-- `sections` is JSON: [{"n": 1, "name": "Experiments", "title": "...", "page": 5, "notes": [<Anki note id>, ...]}].
-- Cards written for the guide find their section by tag (src::guide::<slug>::s<n>), so a held draft joins its
-- section deck once it's approved and written, with no bookkeeping here.
CREATE TABLE guide (
    slug TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    deck TEXT NOT NULL,
    doc_id INTEGER,
    courses TEXT NOT NULL DEFAULT '[]',
    sections TEXT NOT NULL DEFAULT '[]',
    active_until TEXT,
    recall_below REAL NOT NULL DEFAULT 0.95,
    uncap INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
)
