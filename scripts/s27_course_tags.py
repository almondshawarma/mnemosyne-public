"""Spring 2027 head start: tag the notes Aman already holds with the spring course each one serves, so he can review
them before Jan 19 (~Focus::Spring27 in config/budget.yaml). Canon: one idea, one note, every course's tag; this only
adds the bare `course::<code>` tag, never removes one. Aman asked for it on 2026-12-08 ("any useful existing anki cards
can get tagged w their relevant courses"); the dry run is docs/runs/2026-12-08-s27-course-tags.md.

Idempotent: each search excludes notes that already carry the course's tag, and every write carries an idempotency key.

Runs inside the api container:  docker compose exec -T api python - [--apply] < scripts/s27_course_tags.py
Without --apply it prints counts and a sample of each course's notes (JSON).
"""
import asyncio
import json
import random
import re
import sqlite3
import sys
from typing import Any

from mnemosyne.anki.core_client import CoreClient
from mnemosyne.config import Settings, read_secret

APPLY = "--apply" in sys.argv
KEY = "mn-s27-course-tags-20261208"


def any_tag(*paths: str) -> str:
    return "(" + " OR ".join(f"tag:topic::{p}*" for p in paths) + ")"


# Each spring course's query, from its syllabus topics (metis state/WINTER.md) over config/topics.yaml's paths.
QUERIES: dict[str, str] = {
    # Çengel: properties, tables, first and second law, cycles, in SI and English units
    "nuen315": any_tag("physics::thermo::temperature", "physics::thermo::heat", "physics::thermo::ideal-gas",
                       "physics::thermo::real-gas", "physics::thermo::processes", "physics::thermo::laws",
                       "physics::thermo::potentials", "physics::thermo::phase-change", "physics::thermo::phases",
                       "metrology::pressure", "metrology::energy", "metrology::fps-and-engineering-units"),
    # Boas ch. 6 + 10, 3, 1, 7
    "phys331": any_tag("math::calculus::vector-calculus", "math::calculus::multivariable", "math::calculus::series",
                       "math::fourier", "math::linear-algebra", "math::complex-numbers"),
    # Hambley: DC and AC circuits, phasors, op-amps
    "ecen215": any_tag("physics::em::circuits", "physics::em::ac-circuits", "physics::em::capacitance",
                       "physics::em::inductance", "physics::em::current", "math::complex-numbers"),
    # binding energy → reactions → decay chains → cross sections → fission and reactivity → interactions
    "nuen302": any_tag("nuclear::structure", "nuclear::mass-energy", "nuclear::decay", "nuclear::fission",
                       "nuclear::cross-sections", "nuclear::reactor-physics", "nuclear::detection",
                       "nuclear::dosimetry"),   # relativity is PHYS 309's; NUEN 302 only reviews it
    # Thornton & Rex: relativity, quantum, atoms, statistical physics, nuclear and particle
    "phys309": any_tag("physics::relativity", "physics::quantum", "physics::particle", "physics::thermo::statistical",
                       "physics::thermo::radiation", "nuclear::structure"),
    # bonding, crystals, defects, diffusion, radiation damage, mechanical properties
    "nuen265": any_tag("chemistry::bonding", "chemistry::atomic-structure", "chemistry::periodic-trends",
                       "mechanics::materials", "physics::thermo::expansion", "physics::thermo::phases"),
}


async def ids(core: CoreClient, query: str) -> list[int]:
    out: list[int] = []
    offset = 0
    while True:
        page = await core.call("anki_notes_search", {"query": query, "offset": offset, "limit": 100})
        out += [int(i["id"]) for i in page["items"]]
        if not page.get("has_more"):
            return out
        offset += 100


def sample(con: sqlite3.Connection, nids: list[int], k: int = 8) -> list[str]:
    picked = random.Random(0).sample(nids, min(k, len(nids)))
    out: list[str] = []
    for nid in picked:
        row = con.execute("SELECT * FROM note_text WHERE note_id = ?", (nid,)).fetchone()
        text = " ".join(str(v) for k_, v in dict(row).items() if k_ not in ("note_id",) and isinstance(v, str)) if row else ""
        out.append(f"{nid}: " + re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", text))[:110])
    return out


async def main() -> None:
    s = Settings()
    token = read_secret(s.anki_core_token_file)
    assert token, "the api's anki-core token isn't readable here"
    core = CoreClient(s.anki_core_url, token)
    con = sqlite3.connect(f"file:{s.ledger}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    report: dict[str, Any] = {"apply": APPLY, "courses": {}}
    for code, q in QUERIES.items():
        tag = f"course::{code}"
        todo = await ids(core, f"{q} -tag:{tag}")
        have = await ids(core, f"tag:{tag}")
        row: dict[str, Any] = {"query": q, "to_tag": len(todo), "already": len(have), "sample": sample(con, todo)}
        if APPLY and todo:
            for i in range(0, len(todo), 50):   # anki-core takes 1–50 notes a call
                await core.call("anki_notes_add_tags", {"note_ids": todo[i:i + 50], "tags": [tag],
                                                        "idempotency_key": f"{KEY}-{code}-{i // 50}"})
            row["after"] = len(await ids(core, f"tag:{tag}"))
        report["courses"][code] = row
    print(json.dumps(report, ensure_ascii=False, indent=1))


asyncio.run(main())
