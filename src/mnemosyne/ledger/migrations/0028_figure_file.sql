-- Figures on cards (docs/figures-plan.md): an M-Occlusion card's image, cropped from its lecture slide when the
-- lecture is carded. Kept here until the card is written (anki_media_store; media_file then records it) and for the
-- review page, which draws the masks over it. Same crop, same bytes, same filename: re-carding stores nothing new.
CREATE TABLE figure_file (
  filename   TEXT PRIMARY KEY,         -- mn_fig_<sha>.png|jpg, what the card's Image field references
  data       BLOB NOT NULL,
  doc_id     INTEGER NOT NULL,         -- the Paperless document it was cropped from
  page       INTEGER NOT NULL,         -- 1-based
  crop_json  TEXT NOT NULL,            -- [x0, y0, x1, y1] in PDF points
  created_at TEXT NOT NULL
);
