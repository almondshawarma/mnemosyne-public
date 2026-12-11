"""Turn a card payload into files Anki Desktop imports, for someone with no server (SETUP.md, "Just the cards").

    uv run scripts/cards_to_anki.py PAYLOAD.json [--out DIR]

The payload is the skill's JSON ({"source": …, "cards": […]}). Every card passes the same checks as on the server; if
any fails, nothing is written. Otherwise there's one tab-separated file per note type, for File → Import. The files
carry their own note type, deck, and tags, so the import dialog's defaults are right.
"""
import argparse
import csv
import json
import sys
from pathlib import Path

from mnemosyne.cards import OCCLUSION, Payload, Schema, note_tags, uuid7

ROOT = Path(__file__).resolve().parent.parent


def load_schema() -> Schema:
    return Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml", ROOT / "config" / "topics.yaml")


def problems(payload: Payload, schema: Schema) -> list[str]:
    out: list[str] = []
    for i, card in enumerate(payload.cards, 1):
        found = schema.problems(card) + schema.tag_problems(card)
        if card.note_type == OCCLUSION or card.image is not None:
            found.append("cards with pictures need the server")
        out += [f"card {i}: {p}" for p in found]
    return out


def files(payload: Payload, schema: Schema) -> dict[str, list[list[str]]]:
    """Rows per note type: deck, tags, then the note type's fields in order."""
    out: dict[str, list[list[str]]] = {}
    for card in payload.cards:
        fields = schema.note_fields(card, str(uuid7()))
        out.setdefault(card.note_type, []).append(
            [card.deck, " ".join(note_tags(card, probation=False)), *fields.values()])
    return out


def write(payload: Payload, schema: Schema, out: Path, stem: str) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for note_type, rows in files(payload, schema).items():
        path = out / f"{stem}-{note_type}.txt"
        with path.open("w", encoding="utf-8", newline="") as f:
            f.write(f"#separator:tab\n#html:true\n#notetype:{note_type}\n#deck column:1\n#tags column:2\n")
            csv.writer(f, delimiter="\t", quoting=csv.QUOTE_ALL, lineterminator="\n").writerows(rows)
        written.append(path)
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("payload", type=Path)
    ap.add_argument("--out", type=Path, default=Path("cards"))
    args = ap.parse_args()
    payload = Payload.model_validate(json.loads(args.payload.read_text(encoding="utf-8")))
    schema = load_schema()
    if found := problems(payload, schema):
        sys.exit("\n".join(found))
    for path in write(payload, schema, args.out, args.payload.stem):
        print(path)


if __name__ == "__main__":
    main()
