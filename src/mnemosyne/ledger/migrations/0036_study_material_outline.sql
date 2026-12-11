-- Each study material's PDF outline (materials.py, 2026-12-02): the bookmarks LaTeX writes (a set's parts and
-- sections, where its solutions start), so /study and chats can open a material at the right page. Read from the
-- newest version and kept until Paperless's `modified` moves (a new version or an edit).
-- outline_json: [{level, title, page}]; outline_at: the `modified` it was read at (NULL: read it on the next sync).
ALTER TABLE study_material ADD COLUMN outline_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE study_material ADD COLUMN outline_at TEXT;
