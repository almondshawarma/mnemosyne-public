"""A guide's gen_cards.py in a few lines: card builders that know the guide's pages, and a local run of the checks
/inbox makes (schema, tag vocabulary, number gate), so a bad card fails here and not on /review.

    g = Guide("nuen315-headstart", "NUEN315-Start", "nuen315")      # slug, deck, course (None for self-study: Core)
    g.basic("3.2", "definition", ["topic::..."], "Front", "Back", "spoken front", "spoken back", "Elaboration")
    g.write()

Section numbers become pages from build/guide.toc, so run scripts/check_tex.py first. A card without spoken fields is
mode visual. `write()` writes cards.json beside the guide and prints a per-section count.
"""

import json
import re
import sys
from collections import Counter
from pathlib import Path

from mnemosyne.cards import CardIn, Schema
from mnemosyne.verify.quantities import verify_card

ROOT = Path(__file__).parents[2]
CONFIG = ROOT / "config"


def chk(q: str, v: str, tol: str = "3%") -> dict[str, str]:
    return {"quantity": q, "value": v, "tolerance": tol}


def plain(tex: str) -> str:
    """A heading as text: `\\texorpdfstring{$h$}{h}` → h, math and commands stripped."""
    s = re.sub(r"\\texorpdfstring\s*\{(?:[^{}]|\{[^{}]*\})*\}\s*\{([^{}]*)\}", r"\1", tex)
    s = s.replace("--", "–").replace("\\,", " ").replace("~", " ")
    return re.sub(r"\s+", " ", re.sub(r"\\[a-zA-Z]+\s*|[{}$]", "", s)).strip()


class Guide:
    def __init__(self, slug: str, deck: str, course: str | None, links: str = "{doc}") -> None:
        self.slug, self.deck, self.course, self.links = slug, deck, course, links
        self.dir = Path(__file__).parent / slug
        self.cards: list[dict[str, object]] = []
        self.heads: dict[str, tuple[int, str]] = {}
        toc = next(iter(sorted((self.dir / "build").glob("*.toc"))), None)
        if toc is None:
            sys.exit(f"{slug}: no build/*.toc, run scripts/check_tex.py on the guide first")
        for line in toc.read_text(encoding="utf-8").splitlines():
            m = re.match(r"\\contentsline \{\w+\}\{\\numberline \{([\d.]+)\}(.*)\}\{(\d+)\}\{[^}]*\}", line)
            if m:
                self.heads[m[1]] = (int(m[3]), plain(m[2]))

    def _add(self, where: str, typ: str, topics: list[str], note_type: str, fields: dict[str, str],
             checks: list[dict[str, str]], speak: tuple[str, str], deck: str | None) -> None:
        page, head = self.heads[where]
        audio = all(fields.get(k, "").strip() for k in speak)
        tags = [*([f"course::{self.course}"] if self.course else []), *topics, f"type::{typ}",
                f"src::guide::{self.slug}::s{where.split('.')[0]}"]
        self.cards.append({
            "note_type": note_type, "deck": deck or ("Now" if self.course else "Core"),
            "fields": {k: v for k, v in fields.items() if v} |
                      {"Source": f"{self.deck} guide p. {page}, §{where} {head}", "SourceLink": self.links},
            "tags": tags, "mode": "audio" if audio else "visual", "checks": checks})

    def basic(self, where: str, typ: str, topics: list[str], front: str, back: str, sfront: str = "", sback: str = "",
              elab: str = "", checks: list[dict[str, str]] | None = None, deck: str | None = None) -> None:
        self._add(where, typ, topics, "M-Basic", {"Front": front, "Back": back, "SpeakFront": sfront,
                  "SpeakBack": sback, "Elaboration": elab}, checks or [], ("SpeakFront", "SpeakBack"), deck)

    def est(self, where: str, topics: list[str], q: str, a: str, anchor: str, sq: str, sa: str,
            checks: list[dict[str, str]], deck: str | None = "Core") -> None:
        self._add(where, "anchor", topics, "M-Estimate", {"Question": q, "Answer": a, "Anchor": anchor,
                  "SpeakQuestion": sq, "SpeakAnswer": sa}, checks, ("SpeakQuestion", "SpeakAnswer"), deck)

    def err(self, where: str, topics: list[str], situation: str, trap: str, fix: str, why: str, ss: str = "",
            sf: str = "") -> None:
        self._add(where, "trap", topics, "M-Error", {"Situation": situation, "Trap": trap, "Fix": fix, "Why": why,
                  "SpeakSituation": ss, "SpeakFix": sf}, [], ("SpeakSituation", "SpeakFix"), None)

    def write(self) -> None:
        schema = Schema.load(ROOT / "desktop" / "notetypes", CONFIG / "decks.yaml", CONFIG / "topics.yaml")
        bad: list[str] = []
        for c in self.cards:
            card = CardIn.model_validate(c)
            lead = next(iter(card.fields.values()))
            bad += [f"{lead[:60]}: {p}" for p in schema.problems(card) + schema.tag_problems(card)]
            v = verify_card(card.note_type, card.tags, [x.model_dump() for x in card.checks],
                            ROOT / "data" / "anchors.yaml")
            if v.status != "pass":
                bad.append(f"{lead[:60]}: number check {v.status}: {v.detail[:200]}")
            # a raw < or > inside math is read as an HTML tag (CLAUDE.md, Anki gotchas)
            for k, x in card.fields.items():
                if any(re.search(r"[<>]", m) for m in re.findall(r"\\\((.*?)\\\)", x)):
                    bad.append(f"{lead[:60]}: {k} has a raw < or > in math")
        fronts = Counter(str(next(iter(c["fields"].values()))) for c in self.cards)  # type: ignore[attr-defined]
        bad += [f"two cards ask: {f}" for f, n in fronts.items() if n > 1]
        if bad:
            sys.exit("\n".join(bad))
        payload = {"source": {"kind": "chat", "course": self.course.upper() if self.course else None,
                              "ref": f"guide {self.slug}", "link": None}, "cards": self.cards}
        (self.dir / "cards.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                                             encoding="utf-8", newline="\n")
        per = Counter(t.rsplit("::", 1)[1] for c in self.cards for t in c["tags"] if "src::guide" in t)  # type: ignore[attr-defined]
        print(f"{self.slug}: {len(self.cards)} cards {dict(sorted(per.items()))}, "
              f"{sum(c['mode'] == 'audio' for c in self.cards)} audio")
