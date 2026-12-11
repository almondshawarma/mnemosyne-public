"""scripts/cards_to_anki.py: what it writes goes into a throwaway collection through Anki's own importer."""
import importlib.util
import runpy
from pathlib import Path
from typing import Any

import pytest
from anki.collection import Collection, ImportCsvRequest

from mnemosyne.cards import Payload

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("cards_to_anki", ROOT / "scripts" / "cards_to_anki.py")
assert spec and spec.loader
c2a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c2a)

BASIC: dict[str, Any] = {
    "note_type": "M-Basic", "deck": "Core", "mode": "audio",
    "fields": {"Front": 'Kinetic energy at \\(u\\lt c\\), "slow" limit?', "Back": "\\(\\frac{1}{2}mu^2\\)",
               "SpeakFront": "kinetic energy", "SpeakBack": "one half m u squared", "Source": "a book, p. 3"},
    "tags": ["topic::physics::relativity", "type::result", "src::chat"]}
CLOZE: dict[str, Any] = {
    "note_type": "M-Cloze", "deck": "Now", "mode": "visual", "fields": {"Text": "A {{c1::proton}} is positive."},
    "tags": ["topic::physics::em::charge", "type::anchor"]}


def payload(*cards: dict[str, Any]) -> Payload:
    return Payload.model_validate({"source": {"kind": "chat"}, "cards": list(cards)})


def test_anki_imports_the_files(tmp_path: Path) -> None:
    col = Collection(str(tmp_path / "c.anki2"))
    try:
        runpy.run_path(str(ROOT / "scripts" / "anki_apply.py"))["notetypes"](col, dry_run=False)
        for _ in range(2):   # importing the same cards again adds nothing
            for path in c2a.write(payload(BASIC, CLOZE), c2a.load_schema(), tmp_path / "out", "batch"):
                col.import_csv(ImportCsvRequest(path=str(path), metadata=col.get_csv_metadata(str(path), None)))
        assert col.note_count() == 2
        [nid] = col.find_notes("note:M-Basic deck:Core tag:gen::ai tag:type::result tag:mode::audio")
        note = col.get_note(nid)
        assert note["Front"] == BASIC["fields"]["Front"] and note["Back"] == BASIC["fields"]["Back"]
        assert note["MnemosyneID"]
        assert col.find_notes("note:M-Cloze deck:Now")
    finally:
        col.close()


@pytest.mark.parametrize("change", [{"deck": "Nowhere"}, {"tags": ["topic::no::such", "type::result"]},
                                    {"image": "mn_fig_0123456789abcdef0123.png", "mode": "visual"}])
def test_a_bad_card_is_named(change: dict[str, Any]) -> None:
    found = c2a.problems(payload(CLOZE, {**BASIC, **change}), c2a.load_schema())
    assert found and all(p.startswith("card 2: ") for p in found)
