-- Exams that cover through the end of the course (Aman, 2026-11-12: the cumulative finals, and NUEN 201's final
-- from L15 on). A map set by hand stops at the lectures carded that day, so these grow: each morning before the
-- exam decks build, every carded lecture of the course from the map's first lecture on joins it (exams.extend).
ALTER TABLE exam ADD COLUMN through_end INTEGER NOT NULL DEFAULT 0;
