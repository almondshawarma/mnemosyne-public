"""Photos on cards (figures.py "photos", docs/figures-plan.md "Photos"): uploads re-encoded and cropped, occlusion by
named regions with printed tags, a visual ID card's photo, the review page's push, and the writer storing them."""
import asyncio
import json
import sqlite3
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pymupdf  # pyright: ignore[reportMissingTypeStubs]
import pytest
from anki.collection import Collection
from pydantic import ValidationError

from mnemosyne import figures, reviews
from mnemosyne.cards import CardIn, Payload, Schema, Source
from mnemosyne.inbox import Verdict, propose
from mnemosyne.ledger import db, store
from mnemosyne.schedule.governor import Budget
from mnemosyne.write import write_approved

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from anki_apply import notetypes

TAGS = ["topic::instrumentation::nim", "topic::nuclear::tamutrap", "type::definition", "src::notes"]


def photo(w: int = 1200, h: int = 900) -> bytes:
    """A stand-in for a phone photo: three coloured 'modules' on a grey 'rack'."""
    doc: Any = pymupdf.open()  # pyright: ignore[reportUnknownMemberType]
    p: Any = doc.new_page(width=w, height=h)
    p.draw_rect(p.rect, color=None, fill=(0.6, 0.6, 0.62))
    for i, colour in enumerate(((0.8, 0.2, 0.2), (0.2, 0.6, 0.3), (0.2, 0.3, 0.8))):
        p.draw_rect((100 + i * 350, 150, 350 + i * 350, 750), color=None, fill=colour)
    data = bytes(p.get_pixmap(alpha=False).tobytes("jpeg"))
    doc.close()
    return data


@pytest.fixture
def con(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "helios.db")
    db.migrate(c)
    yield c
    c.close()


def upload(con: sqlite3.Connection, crop: list[float] | None = None) -> str:
    fig = figures.ingest(photo(), crop)
    figures.save(con, fig, 0, 0, "photo")
    return fig.filename


def rack(image: str, regions: list[dict[str, Any]] | None = None, **over: Any) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "note_type": "M-Occlusion", "deck": "Core", "mode": "visual",
        "fields": {"Header": "NIM bin, 32Ar counting station (lab photo): name the hidden module",
                   "Source": "Aman's photo, 2026-11-06"},
        "tags": TAGS, "figure": {"image": image, "regions": regions or [
            {"label": "HV supply", "box": [0.08, 0.17, 0.29, 0.83]},
            {"label": "Delay box", "box": [0.37, 0.17, 0.58, 0.83]},
            {"label": "Discriminator", "box": [0.67, 0.17, 0.88, 0.83]}]}}
    raw.update(over)
    return raw


def id_card(image: str) -> dict[str, Any]:
    return {"note_type": "M-Basic", "deck": "Core", "mode": "visual", "image": image,
            "fields": {"Front": "Connector with the white insulator standing proud of the shell (photo)",
                       "Back": "SHV", "Source": "Wikimedia Commons, CC BY-SA 4.0"},
            "tags": ["topic::instrumentation::connectors", "topic::nuclear::tamutrap", "type::definition", "src::notes"]}


def test_an_upload_is_cropped_scaled_and_reencoded_the_same_way_every_time() -> None:
    whole = figures.ingest(photo(4000, 3000))
    assert figures.size(whole.data) == (1600, 1200), "long side down to PHOTO_PX"
    assert whole.data[:2] == b"\xff\xd8" and b"Exif" not in whole.data[:200], "a fresh JPEG, no EXIF"
    left = figures.ingest(photo(), [0.0, 0.0, 0.5, 1.0])
    assert figures.size(left.data) == (600, 900), "the crop leaves the right half (a person) out"
    assert figures.ingest(photo(), [0.0, 0.0, 0.5, 1.0]).filename == left.filename, "same photo, same file"
    with pytest.raises(ValueError):
        figures.ingest(photo(), [0.5, 0.0, 0.2, 1.0])


def test_regions_become_printed_tags_and_the_occlusion_hides_them() -> None:
    base = figures.ingest(photo()).data
    fig = figures.labelled(base, [("HV supply", [0.08, 0.17, 0.29, 0.83], None),
                                  ("Delay box", [0.37, 0.17, 0.58, 0.83], None)])
    assert figures.size(fig.data) == figures.size(base), "the labelled photo keeps its size"
    assert fig.occlusion.count("{{c1::") == 1 and fig.occlusion.count("{{c2::") == 1
    first = fig.occlusion.split("<br>")[0]
    left = float(first.split("left=")[1].split(":")[0])
    assert 0.08 <= left < 0.12, "the tag sits at its part's top-left corner"
    assert figures.labelled(base, [("HV supply", [0.08, 0.17, 0.29, 0.83], None),
                                   ("Delay box", [0.37, 0.17, 0.58, 0.83], None)]).filename == fig.filename


def test_a_tag_can_cover_the_parts_own_name_plate_and_corner_tags_never_overlap() -> None:
    base = figures.ingest(photo()).data
    plate = [0.10, 0.18, 0.27, 0.24]
    fig = figures.labelled(base, [("HV supply", [0.08, 0.17, 0.29, 0.83], plate)])
    left, top = (float(fig.occlusion.split(k)[1].split(":")[0]) for k in ("left=", "top="))
    assert abs(left - 0.10) < 0.01 and abs(top - 0.18) < 0.01, "the mask is where the name plate is"
    side_by_side = figures.labelled(base, [("Fan-in/fan-out", [0.70, 0.2, 0.75, 0.8], None),
                                           ("Bin power", [0.75, 0.2, 0.80, 0.8], None)])
    tops = [float(part.split("top=")[1].split(":")[0]) for part in side_by_side.occlusion.split("<br>")]
    assert tops[1] > tops[0] + 0.02, "the second tag moves down past the first"
    twins = figures.labelled(base, [("Logic unit", [0.1, 0.2, 0.2, 0.8], None), ("Delay box", [0.4, 0.2, 0.5, 0.8], None),
                                    ("Logic unit", [0.7, 0.2, 0.8, 0.8], None)])
    assert twins.occlusion.count("{{c1::") == 2 and twins.occlusion.count("{{c2::") == 1, "twins hide together"
    assert twins.found == ["Logic unit", "Delay box"]
    assert not figures.printable("50 Ω terminator") and figures.printable("Ortec 579 fast filter amp")
    assert figures.printable("³²Ar target"), "Latin-1 has ² and ³"


def test_photo_cards_resolve_or_say_why(con: sqlite3.Connection) -> None:
    image = upload(con)
    occ, basic = CardIn.model_validate(rack(image)), CardIn.model_validate(id_card(image))
    missing = CardIn.model_validate(rack("mn_fig_" + "0" * 20 + ".jpg"))
    greek = CardIn.model_validate(rack(image, [{"label": "50 Ω terminator", "box": [0.1, 0.1, 0.3, 0.3]}]))
    out, skipped = figures.attach_photos(con, [occ, basic, missing, greek])
    assert [c.note_type for c in out] == ["M-Occlusion", "M-Basic"]
    resolved, shown = out
    assert resolved.figure is None and resolved.fields["Occlusion"].count("image-occlusion") == 3
    name = figures.filename_in(resolved.fields["Image"])
    assert name and name != image and figures.load(con, name), "the labelled render is kept for the writer"
    assert shown.image is None and f'<img src="{image}"' in shown.fields["Front"]
    assert shown.fields["Front"].startswith("Connector with the white insulator"), "the words stay the cue"
    assert "isn't uploaded" in skipped[0]["why"] and "can't print" in skipped[1]["why"]
    schema = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")
    assert schema.problems(resolved) == [] and schema.problems(shown) == []


def test_schema_rules_for_photo_cards(con: sqlite3.Connection) -> None:
    schema = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")
    image = upload(con)
    with pytest.raises(ValidationError):
        CardIn.model_validate(rack(image, figure={"image": image, "regions": [], "page": 1}))
    with pytest.raises(ValidationError):
        CardIn.model_validate(rack(image, [{"label": "x", "box": [0.5, 0.1, 0.2, 0.3]}]))
    with pytest.raises(ValidationError):
        CardIn.model_validate(rack("photo.jpg"))
    audio = CardIn.model_validate({**id_card(image), "mode": "audio",
                                   "fields": {**id_card(image)["fields"], "SpeakFront": "s", "SpeakBack": "b"}})
    assert any("mode visual" in p for p in schema.problems(audio))
    wrong = CardIn.model_validate({**id_card(image), "note_type": "M-Error", "fields": {"Situation": "s"}})
    assert any("only M-Basic" in p for p in schema.problems(wrong))


def test_the_review_page_push_resolves_photos_and_flags_the_rest(con: sqlite3.Connection) -> None:
    schema = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")
    image = upload(con)
    body = reviews.ReviewIn(id="lab-floor-test", title="t", source=Source(kind="notes"), cards=[
        {**rack(image), "key": "rack", "why": "dense photo", "canon": [24]},
        {**id_card(image), "key": "shv"},
        {**rack("mn_fig_" + "1" * 20 + ".jpg"), "key": "lost"}])
    body, skips = reviews.with_photos(con, body)
    assert body.cards[0]["why"] == "dense photo" and body.cards[0]["figure"] is None, "review keys kept"
    parsed = {key: (card, problems) for key, _pos, _raw, card, problems in reviews.parse_cards(body, schema)}
    assert parsed["rack"][0] is not None and parsed["shv"][0] is not None
    assert parsed["lost"][0] is None and any("not resolved" in p for p in parsed["lost"][1] or [])
    assert len(skips) == 1


class MediaCore:
    def __init__(self) -> None:
        self.stored: list[str] = []
        self.upserted: list[dict[str, Any]] = []

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        assert tool == "anki_media_store"
        self.stored.append(arguments["filename"])
        return {"state": "committed"}

    async def upsert(self, notes: list[dict[str, Any]], idempotency_key: str) -> dict[str, Any]:
        self.upserted.extend(notes)
        return {"result": {"notes": [{"key": n["fields"]["MnemosyneID"], "note_id": 1} for n in notes],
                           "created": len(notes)}, "remote_synced": True}


def test_the_writer_stores_a_visual_cards_photo_before_the_note(con: sqlite3.Connection) -> None:
    schema = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")
    image = upload(con)
    cards, _ = figures.attach_photos(con, [CardIn.model_validate(id_card(image)), CardIn.model_validate(rack(image))])
    propose(con, schema, Payload(source=Source(kind="notes"), cards=cards), "review", lambda _i, _c: Verdict(approved=True))
    core = MediaCore()
    out = asyncio.run(write_approved(con, core))  # type: ignore[arg-type]
    assert image in core.stored and len(core.stored) == 2 and len(core.upserted) == 2
    assert out.get("figure_waiting", 0) == 0


def test_a_photo_occlusion_note_parses_in_anki(con: sqlite3.Connection, tmp_path: Path) -> None:
    [card], _ = figures.attach_photos(con, [CardIn.model_validate(rack(upload(con)))])
    name = figures.filename_in(card.fields["Image"]) or ""
    col = Collection(str(tmp_path / "c.anki2"))
    try:
        notetypes(col, dry_run=False)
        m = col.models.by_name("M-Occlusion")
        assert m is not None
        (tmp_path / name).write_bytes(figures.load(con, name) or b"")
        note = col.new_note(m)
        note["Image"] = figures.image_field(col.media.add_file(str(tmp_path / name)))
        note["Occlusion"] = card.fields["Occlusion"]
        deck = col.decks.id("Core")
        assert deck is not None
        col.add_note(note, deck)
        assert len(note.cards()) == 3, "one card per region"
    finally:
        col.close()


def test_tags_can_be_swapped_in_place_before_a_card_reaches_anki(con: sqlite3.Connection) -> None:
    schema = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")
    card = CardIn.model_validate({"note_type": "M-Basic", "deck": "Core", "mode": "audio",
                                  "fields": {"Front": "f", "Back": "b", "SpeakFront": "f", "SpeakBack": "b"},
                                  "tags": ["topic::nuclear::detectors", "principle::gauss-law", "type::definition"]})
    propose(con, schema, Payload(source=Source(kind="chat"), cards=[card]), "mcp", lambda _i, _c: Verdict(approved=False))
    did = int(con.execute("SELECT id FROM card_draft").fetchone()["id"])
    store.add_draft_tags(con, did, ["topic::nuclear::detection", "principle::flux-and-divergence"],
                         ["topic::nuclear::detectors", "principle::gauss-law"])
    tags = json.loads(con.execute("SELECT tags_json FROM card_draft").fetchone()["tags_json"])
    assert tags[:3] == ["topic::nuclear::detection", "principle::flux-and-divergence", "type::definition"], \
        "each replacement takes the old tag's place, so the home domain stays first"
    assert "topic::nuclear::detectors" not in tags
    store.add_draft_tags(con, did, ["topic::nuclear::tamutrap"])
    tags = json.loads(con.execute("SELECT tags_json FROM card_draft").fetchone()["tags_json"])
    assert tags[-1] == "topic::nuclear::tamutrap"


def test_the_governor_leaves_ignored_cards_out() -> None:
    import yaml

    b = Budget.from_yaml(yaml.safe_load((ROOT / "config" / "budget.yaml").read_text(encoding="utf-8")))
    assert b.ignore == "tag:topic::nuclear::tamutrap"
    assert b.without_ignored("rated:15") == "rated:15 -(tag:topic::nuclear::tamutrap)"
    assert Budget.from_yaml({}).without_ignored("is:due") == "is:due"
    labs = [f for f in b.focus if f.name.startswith("Lab")]
    assert [f.name for f in b.focus[:3]] == ["Lab1", "Lab2", "Lab3"], "in his order, before Fresh"
    assert all(f.new_per_day is None and not f.counted and "tag:topic::nuclear::tamutrap" in f.search for f in labs)
    assert labs[-1].search == "tag:topic::nuclear::tamutrap", "the last one catches everything the others left"
