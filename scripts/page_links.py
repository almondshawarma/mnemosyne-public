"""Point written cards' SourceLink at their page in the PDF (Paperless's preview) instead of the details page.

Runs in the api container (it reads the Ledger, Paperless, and anki-core as the api does):

    docker compose exec -T api python - < scripts/page_links.py > page-links.json            # dry run: the diff
    docker compose exec -T api python - --apply /tmp/page-links.json < scripts/page_links.py  # apply it

The dry run reads each note's fields from Anki, finds its page (pagelink.locate: the page Source names, else the
label it cites, else its words), and prints a JSON diff with how each page was found and the page's first line as
evidence. `pages` in the diff (draft id → page) overrides a page by hand; edit it before applying. Apply writes only
notes whose SourceLink in Anki still equals the diff's `before`, then the same link to the Ledger draft. Re-running
is a no-op: written notes already have their `after`.
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from mnemosyne import pagelink
from mnemosyne.anki.core_client import CoreClient
from mnemosyne.config import Settings, read_secret
from mnemosyne.extract import texts as page_texts
from mnemosyne.ingest.paperless import Paperless
from mnemosyne.ledger import db, store
from mnemosyne.merge import note_fields


def clients() -> tuple[Any, CoreClient, Paperless]:
    s = Settings()
    core_token, paperless_token = read_secret(s.anki_core_token_file), read_secret(s.paperless_token_file)
    assert core_token and paperless_token, "the api's secrets aren't readable here"
    return (db.connect(s.ledger), CoreClient(s.anki_core_url, core_token),
            Paperless(s.paperless_url, paperless_token, s.paperless_public_url))


def first_line(text: str) -> str:
    return next((ln.strip() for ln in text.splitlines() if ln.strip()), "")[:80]


async def plan() -> dict[str, Any]:
    con, core, paperless = clients()
    rows = con.execute("SELECT id, note_id FROM card_draft WHERE status = 'written' AND note_id IS NOT NULL"
                       " AND json_extract(fields_json, '$.SourceLink') LIKE '%/documents/%' ORDER BY id").fetchall()
    texts: dict[int, dict[int, str]] = {}
    changes: list[dict[str, Any]] = []
    gone: list[int] = []
    for r in rows:
        try:
            note = await core.call("anki_notes_get", {"note_id": int(r["note_id"])})
        except Exception:  # noqa: BLE001 -- a deleted note has nothing to fix
            gone.append(int(r["note_id"]))
            continue
        fields = note_fields(note)
        before, source = fields.get("SourceLink", ""), fields.get("Source", "")
        doc = pagelink.doc_of(before)
        if doc is None:
            continue
        page, how = pagelink.page_in(source), "source"
        if page is None:
            if doc not in texts:
                texts[doc] = page_texts(await paperless.download(doc, original=False))
            page, how = pagelink.find(source, pagelink.card_text(fields), texts[doc])
        after = pagelink.at_page(before, page)
        if after == before:
            continue
        change: dict[str, Any] = {"draft": int(r["id"]), "note_id": int(r["note_id"]), "doc": doc, "page": page,
                                  "how": how, "source": source, "before": before, "after": after}
        if how != "source":
            change["card"] = pagelink.card_text(fields)[:120]
            if page is not None:
                change["evidence"] = first_line(texts[doc].get(page, ""))
        changes.append(change)
    hows: dict[str, int] = {}
    for c in changes:
        hows[c["how"]] = hows.get(c["how"], 0) + 1
    return {"summary": {"notes": len(rows), "changes": len(changes), "by": hows, "gone": gone},
            "pages": {}, "changes": changes}


async def apply(diff: dict[str, Any]) -> dict[str, Any]:
    con, core, _ = clients()
    by_hand = {int(k): int(v) for k, v in diff.get("pages", {}).items()}
    out = {"updated": 0, "skipped": 0, "rejected": 0}
    for c in diff["changes"]:
        after = pagelink.at_page(c["before"], by_hand[c["draft"]]) if c["draft"] in by_hand else c["after"]
        have = note_fields(await core.call("anki_notes_get", {"note_id": c["note_id"]})).get("SourceLink", "")
        if have == after:
            out["skipped"] += 1                       # already done
        elif have != c["before"]:
            out["rejected"] += 1                      # changed since the dry run: left alone
            print(f"changed since the diff: note {c['note_id']}: {have!r}", file=sys.stderr)
            continue
        else:
            await core.call("anki_notes_update_fields", {"note_id": c["note_id"], "fields": {"SourceLink": after},
                                                         "idempotency_key": f"mn-pagelink-{c['note_id']}-{after}"})
            out["updated"] += 1
        store.set_link(con, c["draft"], after)
    return out


if __name__ == "__main__":
    if "--apply" in sys.argv:
        path = Path(sys.argv[sys.argv.index("--apply") + 1])
        result = asyncio.run(apply(json.loads(path.read_text(encoding="utf-8"))))
    else:
        result = asyncio.run(plan())
    print(json.dumps(result, indent=1, ensure_ascii=False))
