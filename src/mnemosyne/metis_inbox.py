"""Card payloads a session left in metis's `cards/inbox/` because it could commit to metis but couldn't reach the api
(the fallback of metis's unpack skill, metis:unpack). The 04:15 job proposes them, after the Obelisk's nightly pull of metis.

Proposing writes Ledger drafts only, never the collection, and every card is held for Aman. Re-proposing a file is
a no-op (the payload hash), so files stay where they are and each night's run over them changes nothing.
"""

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import cast

import structlog
from pydantic import ValidationError

from mnemosyne.cards import Payload

log = structlog.get_logger()
ORIGIN = "metis"

Propose = Callable[[Payload, str], Awaitable[dict[str, object]]]


async def propose_all(inbox: Path, propose: Propose) -> dict[str, int]:
    """Each `*.json` in the inbox, oldest name first. Returns the job summary (created, skipped, rejected)."""
    summary = {"files": 0, "created": 0, "skipped": 0, "rejected": 0, "unreadable": 0}
    if not inbox.is_dir():
        log.warning("metis_inbox_missing", path=str(inbox))
        return summary
    for path in sorted(inbox.glob("*.json")):
        summary["files"] += 1
        try:
            payload = Payload.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, ValidationError) as e:
            summary["unreadable"] += 1
            log.warning("metis_inbox_unreadable", file=path.name, error=str(e)[:300])
            continue
        out = await propose(payload, ORIGIN)
        if out.get("already_proposed"):
            summary["skipped"] += 1
            continue
        invalid = out.get("invalid")
        rejected = len(cast(list[object], invalid)) if isinstance(invalid, list) else 0
        created = out.get("created")
        summary["created"] += created if isinstance(created, int) else 0
        summary["rejected"] += rejected
        log.info("metis_inbox_proposed", file=path.name, batch=out.get("batch_id"), created=created,
                 rejected=rejected)
    return summary
