-- An exam set filed the guide way (Aman, 2026-11-16): its sections are the exam's own section decks, so it
-- builds none of its own. NULL for a guide with ~Guide:: decks.
ALTER TABLE guide ADD COLUMN exam TEXT;
