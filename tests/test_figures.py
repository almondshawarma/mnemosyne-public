"""Figure cards (figures.py, docs/figures-plan.md): labels found from the slide's text, the Occlusion field Anki reads,
the pipeline's rules for them, and the writer storing each image once."""
import asyncio
import sqlite3
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pymupdf  # pyright: ignore[reportMissingTypeStubs]
import pytest
from anki.collection import Collection

from mnemosyne import figures
from mnemosyne.cards import CardIn, Payload, Schema, Source
from mnemosyne.inbox import Verdict, propose
from mnemosyne.ledger import db, store
from mnemosyne.write import write_approved

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from anki_apply import notetypes

TAG = "course::phys217::l11-practical-dc-motors-and-generators"
ON = {"enabled": True, "max_px": 600, "max_per_lecture": 2}


def slide() -> bytes:
    """A 720×540 slide: a bullet line, a circuit drawn as vector lines with two callouts beside it, and on a second
    page an interferometer whose two mirrors share a label and whose detector's label runs over two lines."""
    doc: Any = pymupdf.open()  # pyright: ignore[reportUnknownMemberType]
    p: Any = doc.new_page(width=720, height=540)
    p.insert_text((40, 60), "Series machines have their rotor and stator connected in series", fontsize=14)
    for a, b in (((300, 250), (600, 250)), ((600, 250), (600, 450)), ((600, 450), (300, 450)), ((300, 450), (300, 250))):
        p.draw_line(a, b, color=(0, 0, 0.6), width=2)
    p.draw_circle((300, 350), 40, color=(0, 0, 0.6), width=2)
    p.insert_text((180, 230), "Armature", fontsize=14)
    p.insert_text((480, 225), "Stator Winding", fontsize=14)
    q: Any = doc.new_page(width=720, height=540)
    q.insert_text((40, 60), "Michelson-Morley experiment: the design", fontsize=14)
    q.draw_rect((300, 150, 600, 480), color=(0, 0, 0), width=1)
    q.insert_text((420, 170), "Mirror", fontsize=12)
    q.insert_text((560, 320), "Mirror", fontsize=12)
    q.insert_text((410, 440), "Light", fontsize=12)
    q.insert_text((405, 455), "Detector", fontsize=12)
    data = bytes(doc.tobytes())
    doc.close()
    return data


@pytest.fixture
def con(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    c = db.connect(tmp_path / "helios.db")
    db.migrate(c)
    yield c
    c.close()


def occlusion_card(hide: list[str], page: int = 1, **over: Any) -> CardIn:
    raw: dict[str, Any] = {"note_type": "M-Occlusion", "deck": "Now", "mode": "visual",
                           "fields": {"Header": "Series DC machine (PHYS 217 L11): name the hidden part",
                                      "Source": "PHYS 217 L11 slide 16"},
                           "tags": [TAG, "topic::physics::electromagnetism", "type::definition", "src::slides"],
                           "figure": {"page": page, "hide": hide}}
    raw.update(over)
    return CardIn.model_validate(raw)


def test_callouts_are_found_and_the_crop_takes_in_the_drawing_and_its_labels() -> None:
    fig = figures.resolve(slide(), 1, ["Armature", "Stator winding"], labeler=figures.text_labels)
    assert fig is not None and fig.found == ["Armature", "Stator winding"] and fig.missing == []
    assert fig.crop.y0 > 80, "the bullet line above isn't part of the figure"
    assert fig.crop.x1 >= 600 and fig.crop.y1 >= 450 and fig.crop.x0 <= 180, "the circuit and both callouts"
    assert fig.occlusion.count("{{c1::") == 1 and fig.occlusion.count("{{c2::") == 1
    assert fig.filename.startswith("mn_fig_") and fig.data
    again = figures.resolve(slide(), 1, ["Armature", "Stator winding"], labeler=figures.text_labels)
    assert again is not None and again.filename == fig.filename, "same slide, same file: re-carding stores nothing"


def test_a_repeated_label_hides_every_copy_and_a_label_can_run_over_two_lines() -> None:
    fig = figures.resolve(slide(), 2, ["Mirror", "Light Detector", "Beam splitter"], labeler=figures.text_labels)
    assert fig is not None and fig.found == ["Mirror", "Light Detector"] and fig.missing == ["Beam splitter"]
    assert fig.occlusion.count("{{c1::") == 2, "both mirrors are one card"
    assert fig.occlusion.count("{{c2::") == 1 and "{{c3::" not in fig.occlusion
    assert figures.resolve(slide(), 2, ["Cathode"], labeler=figures.text_labels) is None
    assert figures.resolve(slide(), 9, ["Mirror"], labeler=figures.text_labels) is None


def test_ocr_words_join_into_labels_and_a_word_inside_a_longer_label_doesnt_match() -> None:
    header = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    rows = [  # pixels at 200 dpi, as Tesseract reports them for a picture whose corner is at (100, 100) pt
        "5\t1\t1\t1\t1\t1\t100\t100\t80\t30\t96\tField", "5\t1\t2\t1\t1\t1\t190\t100\t120\t30\t95\twinding",
        "5\t1\t3\t1\t1\t1\t100\t400\t160\t30\t94\tSemi-silvered", "5\t1\t3\t1\t1\t2\t270\t400\t90\t30\t93\tmirror",
        "5\t1\t4\t1\t1\t1\t600\t100\t90\t30\t96\tMirror", "5\t1\t4\t1\t1\t2\t700\t100\t20\t30\t90\t—",
        "5\t1\t5\t1\t1\t1\t600\t700\t90\t30\t20\tnoise"]
    words = figures.tsv_labels("\n".join([header, *rows]), figures.Box(100, 100, 400, 400), 200 / 72)
    assert [w.text for w in words] == ["Field", "winding", "Semi-silvered", "mirror", "Mirror"], "low confidence dropped"
    assert abs(words[0].box.x0 - (100 + 100 * 72 / 200)) < 1e-6, "back in PDF points"
    found = figures.find_labels(words, ["Field winding", "Mirror", "Semi-silvered mirror"])
    assert [h.text for h in found["Field winding"]] == ["Field winding"]
    assert [h.text for h in found["Mirror"]] == ["Mirror"], "not the 'mirror' of 'Semi-silvered mirror'"
    assert len(found["Semi-silvered mirror"]) == 1


def test_a_next_line_without_tall_letters_still_joins_its_label() -> None:
    """Word boxes as Tesseract read them (PDF points). 'series' and 'screen' have no ascenders, so their boxes start
    lower than their lines: NUEN 201 L11 slide 17's 'Balmer / series' and L10 slide 11's 'Zinc sulfide / screen'."""
    def lab(text: str, *box: float) -> figures.Label:
        return figures.Label(text, figures.Box(*box))

    balmer = [lab("Balmer", 229.7, 279.4, 273.2, 290.5), lab("series", 236.5, 300.6, 270.0, 307.4),
              lab("Lyman", 151.2, 442.4, 193.0, 454.7), lab("series", 155.2, 464.0, 189.0, 471.2)]
    found = figures.find_labels(balmer, ["Balmer series", "Lyman series"])
    assert [h.text for h in found["Balmer series"]] == ["Balmer series"] and "Lyman series" in found
    zinc = [lab("Zinc", 295.2, 147.2, 310.0, 152.3), lab("sulfide", 312.5, 147.2, 335.2, 152.3),
            lab("screen", 304.2, 158.0, 325.8, 161.3)]
    assert [h.text for h in figures.find_labels(zinc, ["Zinc sulfide screen"])["Zinc sulfide screen"]] == [
        "Zinc sulfide screen"]
    noise = [lab("Microwave", 100, 50, 150, 58), lab("Tt", 152, 50, 160, 58), lab("Primary", 300, 50, 340, 60),
             lab("coil", 310, 61, 330, 71), lab("~", 342, 50, 350, 60)]
    found = figures.find_labels(noise, ["Microwave", "Primary coil"])
    assert set(found) == {"Microwave", "Primary coil"}, "tick marks and a stray '~' don't make a label longer"
    far = [lab("Balmer", 229.7, 279.4, 273.2, 290.5), lab("series", 236.5, 312.0, 270.0, 318.8)]
    assert figures.find_labels(far, ["Balmer series"]) == {}, "a line further down is another label"


def test_a_missing_label_gets_a_second_look_that_only_adds() -> None:
    calls: list[str] = []

    def second(page: Any, region: figures.Box) -> list[figures.Label]:
        calls.append("second")
        return [figures.Label("Armature", figures.Box(0, 0, 40, 10)),   # a stray copy elsewhere: Armature is found
                figures.Label("Field", figures.Box(560, 300, 590, 312)),
                figures.Label("coil", figures.Box(593, 300, 615, 312))]

    fig = figures.resolve(slide(), 1, ["Armature", "Field coil"], labeler=figures.text_labels, retries=[second, second])
    assert fig is not None and fig.found == ["Armature", "Field coil"] and fig.missing == []
    assert calls == ["second"], "nothing missing after the first retry: the second never runs"
    assert fig.occlusion.count("{{c1::") == 1, "the first pass's Armature is kept, not the retry's stray copy"
    calls.clear()
    assert figures.resolve(slide(), 1, ["Armature"], labeler=figures.text_labels, retries=[second]) is not None
    assert calls == [], "no retry when every label was found"
    merged = figures.merged([figures.Label("Mirror", figures.Box(0, 0, 30, 10))],
                            [figures.Label("mirror", figures.Box(1, 1, 31, 11)), figures.Label("Mirror", figures.Box(90, 0, 120, 10))])
    assert [m.box.x0 for m in merged] == [0, 90], "a word already read isn't added twice; another copy is"


def test_ankis_image_occlusion_reads_the_field(tmp_path: Path) -> None:
    fig = figures.resolve(slide(), 2, ["Mirror", "Light Detector"], labeler=figures.text_labels)
    assert fig is not None
    col = Collection(str(tmp_path / "c.anki2"))
    try:
        notetypes(col, dry_run=False)
        m = col.models.by_name("M-Occlusion")
        assert m is not None
        (tmp_path / fig.filename).write_bytes(fig.data)
        note = col.new_note(m)
        note["Image"] = figures.image_field(col.media.add_file(str(tmp_path / fig.filename)))
        note["Occlusion"] = fig.occlusion
        deck = col.decks.id("Now")
        assert deck is not None
        col.add_note(note, deck)
        assert len(note.cards()) == 2, "one card per label, the two mirrors together"
        parsed = col.get_image_occlusion_note(note.id).note
        assert sorted((o.ordinal, len(o.shapes)) for o in parsed.occlusions) == [(1, 2), (2, 1)], parsed.occlusions
        assert parsed.occlude_inactive
        assert parsed.image_file_name == fig.filename
    finally:
        col.close()


def test_attach_fills_the_card_or_says_why_not(con: sqlite3.Connection) -> None:
    basic = CardIn.model_validate({"note_type": "M-Basic", "deck": "Now", "mode": "audio",
                                   "fields": {"Front": "f", "Back": "b", "SpeakFront": "f", "SpeakBack": "b"},
                                   "tags": [TAG, "type::definition"]})
    cards = [basic, occlusion_card(["Armature", "Stator Winding"]), occlusion_card(["Mirror", "Cathode"], page=2),
             occlusion_card(["Cathode"], page=2)]
    off, skipped = figures.attach(con, slide(), 543, cards, {"enabled": False}, ocr=False)
    assert off == [basic] and len(skipped) == 3 and "off" in skipped[0]["why"]

    out, skipped = figures.attach(con, slide(), 543, cards, ON, ocr=False)
    assert [c.note_type for c in out] == ["M-Basic", "M-Occlusion", "M-Occlusion"]
    series, mirrors = out[1], out[2]
    assert series.figure is None and series.question is None
    assert series.fields["Occlusion"].startswith("{{c1::image-occlusion:rect:")
    name = figures.filename_in(series.fields["Image"])
    assert name is not None and figures.load(con, name), "kept in the Ledger until it's written"
    assert mirrors.question is not None and "'Cathode'" in mirrors.question, "a missing label waits for Aman"
    assert skipped == [{"what": "Series DC machine (PHYS 217 L11): name the hidden part",
                        "why": "none of ['Cathode'] found on slide 2"}]
    third = occlusion_card(["Armature"], page=1, fields={"Header": "Another crop", "Source": "s"},
                           figure={"page": 1, "hide": ["Armature"], "crop": [0.2, 0.35, 0.9, 0.9]})
    _, over = figures.attach(con, slide(), 543, [*cards[1:3], third], {**ON, "max_per_lecture": 2}, ocr=False)
    assert over and "past the lecture's 2 figures" in over[-1]["why"]


def test_schema_rules_for_figure_cards() -> None:
    schema = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")
    assert schema.problems(occlusion_card(["Armature"])) == []
    assert any("needs a `figure`" in p for p in schema.problems(occlusion_card(["Armature"], figure=None)))
    with_image = occlusion_card(["Armature"], fields={"Header": "h", "Image": '<img src="x.png">', "Occlusion": "o"})
    found = schema.problems(with_image)
    assert any("leave them out" in p for p in found) and any("pipeline cropped" in p for p in found)
    assert any("mode visual" in p for p in schema.problems(occlusion_card(["Armature"], mode="audio")))
    basic = CardIn.model_validate({"note_type": "M-Basic", "deck": "Now", "mode": "audio",
                                   "fields": {"Front": "f", "Back": "b", "SpeakFront": "f", "SpeakBack": "b"},
                                   "tags": [TAG, "type::definition"], "figure": {"page": 1, "hide": ["x"]}})
    assert any("only M-Occlusion" in p for p in schema.problems(basic))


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


def test_the_writer_stores_each_image_once_and_holds_a_card_without_one(con: sqlite3.Connection) -> None:
    schema = Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")
    [good], _ = figures.attach(con, slide(), 543, [occlusion_card(["Armature"])], ON, ocr=False)
    lost = good.model_copy(update={"fields": {**good.fields, "Header": "h2", "Image": '<img src="mn_fig_0000.png">'}})
    propose(con, schema, Payload(source=Source(kind="slides"), cards=[good, lost]), "paperless",
            lambda _i, _c: Verdict(approved=True))
    name = figures.filename_in(good.fields["Image"])
    core = MediaCore()
    out = asyncio.run(write_approved(con, core))  # type: ignore[arg-type]
    assert core.stored == [name] and [n["fields"]["Header"] for n in core.upserted] == [good.fields["Header"]]
    assert out["figure_waiting"] == 1
    assert [d.fields["Header"] for d in store.approved_unwritten(con)] == ["h2"], "it waits for the next write"
    asyncio.run(write_approved(con, core))  # type: ignore[arg-type]
    assert core.stored == [name], "stored once"


def test_a_sessions_figure_cards_are_resolved_from_the_lecture_their_source_links(con: sqlite3.Connection) -> None:
    """Back-fill and stuck lectures (stuck.md): a figure card written in a session reads its slide from the Paperless
    document in source.link, as the lecture pipeline does; with no link, it's skipped with why, and the rest stay."""
    from types import SimpleNamespace
    from typing import cast

    from mnemosyne.pipeline import Services, session_figures

    asked: list[int] = []

    async def download(doc_id: int) -> bytes:
        asked.append(doc_id)
        return slide()

    svc = cast(Services, SimpleNamespace(con=con, paperless=SimpleNamespace(download=download),
                                         yaml=lambda name: ON if name == "figures.yaml" else {}))
    text = CardIn.model_validate({"note_type": "M-Basic", "deck": "Now", "mode": "audio",
                                  "fields": {"Front": "In a DC machine, what is the armature?", "Back": "The rotor"},
                                  "tags": [TAG, "topic::physics::electromagnetism", "type::definition", "src::slides"]})
    linked = Source(kind="slides", course="PHYS217", lecture=11, ref="PHYS 217 L11",
                    link="http://paperless.example/documents/543/details")
    payload, skips = asyncio.run(session_figures(svc, Payload(source=linked, cards=[occlusion_card(["Armature"]), text])))
    assert payload is not None and asked == [543] and skips == []
    fig = payload.cards[0]
    assert fig.figure is None and fig.fields["Image"].startswith('<img src="mn_fig_') and "image-occlusion" in fig.fields["Occlusion"]
    assert figures.load(con, figures.filename_in(fig.fields["Image"]) or "") is not None

    bare = Source(kind="slides", course="PHYS217", lecture=11, ref="PHYS 217 L11")
    payload, skips = asyncio.run(session_figures(svc, Payload(source=bare, cards=[occlusion_card(["Armature"]), text])))
    assert payload is not None and [c.note_type for c in payload.cards] == ["M-Basic"]
    assert "Paperless link" in skips[0]["why"] and asked == [543], "no link: nothing downloaded"
    only, _ = asyncio.run(session_figures(svc, Payload(source=bare, cards=[occlusion_card(["Armature"])])))
    assert only is None
