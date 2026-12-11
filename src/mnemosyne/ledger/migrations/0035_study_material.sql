-- Study materials (materials.py, Aman 2026-12-02): every Paperless document he studies from, with what it is (its
-- role) and the exam it's for, rebuilt from Paperless on every poll. Paperless is the source; this is its index, so
-- /study and Claude (GET /study/materials) can put the right sheet in his hand without asking Paperless each time.
CREATE TABLE study_material (
  doc_id        INTEGER PRIMARY KEY,        -- the Paperless document (its root: versions share it)
  course        TEXT NOT NULL,              -- 'PHYS207'
  exam_id       INTEGER,                    -- the exam it's for; NULL when none matched
  role          TEXT NOT NULL,              -- formula-sheet | cheat-sheet | cram-sheet | study-set | practice | key
                                            -- | review | reference | graded
  source        TEXT NOT NULL,              -- field | guide | prep | title | graded: how the role was found
  title         TEXT NOT NULL,              -- as filed in Paperless
  label         TEXT NOT NULL,              -- the title without its course prefix, for buttons
  doc_type      TEXT,
  ai            INTEGER NOT NULL DEFAULT 0, -- tagged ai-generated (Claude wrote it)
  pages         INTEGER,
  versions      INTEGER NOT NULL DEFAULT 1,
  sections_json TEXT NOT NULL DEFAULT '[]', -- a study set's sections: [{n, name, page}]
  added         TEXT,
  modified      TEXT,                       -- Paperless's: a new version or an edit moves it
  synced_at     TEXT NOT NULL
);
CREATE INDEX study_material_course ON study_material (course, exam_id, role);
