-- Guides proposed from a chat (Aman, 2026-11-20): a claude.ai session leaves the PDF in the vault's Sources/.inbox
-- (synced from the laptop) and proposes the manifest; nothing is filed until Aman taps File on /review (invariant 7).
-- `sha256` pins the PDF he saw: filing refuses a file that changed after it was proposed.
CREATE TABLE guide_proposal (
    id TEXT PRIMARY KEY,
    slug TEXT NOT NULL,
    title TEXT NOT NULL,
    manifest TEXT NOT NULL,
    pdf TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    size INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'waiting' CHECK (status IN ('waiting', 'filed', 'rejected', 'failed')),
    doc_id INTEGER,
    error TEXT,
    decided_by TEXT,
    decision_note TEXT,
    created_at TEXT NOT NULL,
    decided_at TEXT
);
CREATE INDEX guide_proposal_status ON guide_proposal (status)
