-- Photos on cards (docs/figures-plan.md, "Photos"; Aman, 2026-11-07): figure_file also keeps photos uploaded through
-- POST /figures (his lab photos, freely licensed Wikimedia ones) and the labelled renders made from them for
-- occlusion. Those have no Paperless document: doc_id and page are 0, and `origin` says what the file is.
ALTER TABLE figure_file ADD COLUMN origin TEXT NOT NULL DEFAULT 'slide';   -- slide | photo | labelled
