"""NUEN 201 L16 page 4: Aman's own working carded as lecture, retagged beyond-course (option A of
docs/runs/2026-11-15-l16-ink.md, Aman's OK in session 2026-11-15). One-off, idempotent: each note is touched only while
it still matches the diff's `before`, and every anki-core write carries an idempotency key.

Runs inside the api container:  docker compose exec -T api python - [--apply] < scripts/l16_ink_apply.py
Without --apply it only prints what it would do.
"""
import asyncio
import json
import sys
from typing import Any

from mnemosyne import questions as qstore
from mnemosyne.anki.core_client import CoreClient
from mnemosyne.config import Settings, read_secret
from mnemosyne.ledger import db
from mnemosyne.ledger.db import now
from mnemosyne.merge import note_fields

APPLY = "--apply" in sys.argv
LECTURE_TAG, BARE = "course::nuen201::l16-quantum-mechanics", "course::nuen201"
SRC_OLD, SRC_NEW = "src::slides", "src::notes"
SOURCE_OLD, SOURCE_NEW = "NUEN201 L16 slide 4", "NUEN201 L16 page 4 (Aman's own working)"
NOTES = {1794354981106: 2692, 1794354981107: 2693, 1794354981108: 2694, 1794354981109: 2695}   # note -> draft
QUESTION = 413
KEY = "mn-l16-ink-20261115"


def retagged(tags: list[str]) -> list[str]:
    swap = {LECTURE_TAG: BARE, SRC_OLD: SRC_NEW}
    return list(dict.fromkeys(swap.get(t, t) for t in tags))


async def main() -> None:
    s = Settings()
    token = read_secret(s.anki_core_token_file)
    assert token, "the api's anki-core token isn't readable here"
    core, con = CoreClient(s.anki_core_url, token), db.connect(s.ledger)
    out: dict[str, Any] = {"apply": APPLY, "notes": [], "drafts": [], "question": None}
    for nid, draft in NOTES.items():
        note = await core.call("anki_notes_get", {"note_id": nid})
        tags = [str(t) for t in note.get("tags", [])]
        source = note_fields(note).get("Source", "")
        done = LECTURE_TAG not in tags and BARE in tags and SRC_NEW in tags and source == SOURCE_NEW
        matches = LECTURE_TAG in tags and source == SOURCE_OLD
        row: dict[str, Any] = {"nid": nid, "tags_before": tags, "source_before": source,
                               "state": "done already" if done else "to change" if matches else "SKIPPED: not as diffed"}
        if matches and APPLY:
            await core.call("anki_notes_add_tags", {"note_ids": [nid], "tags": [BARE, SRC_NEW],
                                                    "idempotency_key": f"{KEY}-{nid}-add"})
            await core.call("anki_notes_remove_tags", {"note_ids": [nid], "tags": [LECTURE_TAG, SRC_OLD],
                                                       "idempotency_key": f"{KEY}-{nid}-remove"})
            await core.call("anki_notes_update_fields", {"note_id": nid, "fields": {"Source": SOURCE_NEW},
                                                         "idempotency_key": f"{KEY}-{nid}-source"})
            after = await core.call("anki_notes_get", {"note_id": nid})
            row |= {"tags_after": after.get("tags"), "source_after": note_fields(after).get("Source")}
        out["notes"].append(row)

        d = con.execute("SELECT tags_json, fields_json FROM card_draft WHERE id = ? AND note_id = ?",
                        (draft, nid)).fetchone()
        if d is None:
            out["drafts"].append({"draft": draft, "state": "SKIPPED: not found for this note"})
            continue
        dtags: list[str] = json.loads(d["tags_json"])
        fields: dict[str, Any] = json.loads(d["fields_json"])
        new_tags = retagged(dtags)
        new_fields = fields | ({"Source": SOURCE_NEW} if fields.get("Source") == SOURCE_OLD else {})
        changed = new_tags != dtags or new_fields != fields
        out["drafts"].append({"draft": draft, "tags_after": new_tags, "source_after": new_fields.get("Source"),
                              "state": "to change" if changed else "done already"})
        if changed and APPLY:
            con.execute("UPDATE card_draft SET tags_json = ?, fields_json = ?, updated_at = ? WHERE id = ?",
                        (json.dumps(new_tags, ensure_ascii=False), json.dumps(new_fields, ensure_ascii=False),
                         now(), draft))

    q = qstore.get(con, QUESTION)
    card: dict[str, Any] | None = q["card"] if q else None
    if q is None or card is None:
        out["question"] = {"id": QUESTION, "state": "SKIPPED: no question or no waiting card"}
    else:
        new_card = card | {"tags": retagged(card.get("tags", [])), "basis": "ink",
                           "fields": card["fields"] | {"Source": SOURCE_NEW}}
        out["question"] = {"id": QUESTION, "status": q.get("status"), "tags_after": new_card["tags"],
                           "state": "done already" if new_card == card else "to change"}
        if new_card != card and APPLY:
            qstore.set_card(con, QUESTION, new_card, None)
    print(json.dumps(out, ensure_ascii=False, indent=1))


asyncio.run(main())
