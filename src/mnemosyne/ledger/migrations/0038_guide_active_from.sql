-- A guide's decks can wait for a day (Aman's spring head start, 2026-12-10: six guides made at once, opened one at a
-- time so their new cards don't all land together). NULL: live as soon as it's filed, as before.
ALTER TABLE guide ADD COLUMN active_from TEXT;
