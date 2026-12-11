"""Guides: the manifest, the section decks (what yields its cards to a guide), and filing the PDF in Paperless."""
import asyncio
from datetime import date
from typing import Any, ClassVar

import pytest

from mnemosyne import guides
from mnemosyne.ingest.paperless import Doc
from mnemosyne.ledger import db

TZ = "America/Chicago"
TODAY = date(2026, 11, 15)
MANIFEST: dict[str, Any] = {
    "slug": "qm-linalg", "title": "QM as linear algebra", "deck": "QM-LinAlg", "courses": ["nuen201", "MATH309"],
    "paperless_tags": ["physics", "math", "no-such-tag"], "active_days": 10,
    "sections": [{"n": 1, "name": "Experiments", "page": 5, "notes": [3, 1, 3]},
                 {"n": 2, "name": "Vectors", "page": 12}]}


def test_manifest_is_checked_and_normalised() -> None:
    g = guides.from_manifest(MANIFEST, TODAY)
    assert g.courses == ("NUEN201", "MATH309")
    assert g.sections[0].notes == (1, 3), "note ids deduplicated and sorted"
    assert g.active_until == date(2026, 11, 25)
    assert g.section_deck(g.sections[1]) == "~Guide::QM-LinAlg::2 Vectors"
    for bad in ({"slug": "QM Lin"}, {"deck": "QM::LinAlg"}, {"sections": [{"name": 'a "b"'}]},
                {"sections": [{"n": 1, "name": "a"}, {"n": 1, "name": "b"}]}):
        with pytest.raises(guides.GuideError):
            guides.from_manifest({**MANIFEST, **bad}, TODAY)


def test_a_section_takes_its_chosen_notes_and_the_cards_written_for_it() -> None:
    g = guides.from_manifest(MANIFEST, TODAY)
    s1, s2 = g.sections
    assert g.search(s1) == ("(nid:1,3 OR tag:src::guide::qm-linalg::s1) -is:suspended "
                            "(is:new OR is:due OR prop:r<0.95)")
    assert g.search(s2).startswith("(tag:src::guide::qm-linalg::s2)"), "no notes chosen: only its own cards"


def test_what_yields_to_a_guide() -> None:
    days = {"~Exam::MATH309-Final-Exam": date(2026, 12, 10), "~Exam::PHYS207-Exam-III": date(2026, 11, 18)}
    assert guides.yields("~Exam::MATH309-Final-Exam", days, TODAY, walks=False)
    assert not guides.yields("~Exam::PHYS207-Exam-III::4 Induction", days, TODAY, walks=True), "exam in 3 days"
    assert guides.yields("~Walk::Due", days, TODAY, walks=True)
    assert not guides.yields("~Walk::Due", days, TODAY, walks=False), "on demand nothing rebuilds the walks"
    assert not guides.yields("My own filtered deck", days, TODAY, walks=True)


def test_ledger_round_trip(tmp_path: Any) -> None:
    con = db.connect(tmp_path / "l.db")
    db.migrate(con)
    g = guides.from_manifest(MANIFEST, TODAY)
    guides.save(con, g)
    back = guides.load(con, "qm-linalg")
    assert back is not None and back.sections == g.sections and back.active_until == g.active_until
    guides.save(con, guides.from_manifest({**MANIFEST, "title": "renamed"}, TODAY))
    assert [x.title for x in guides.all_guides(con)] == ["renamed"], "an upsert, keyed on the slug"


def test_a_guide_can_wait_for_its_day(tmp_path: Any) -> None:
    g = guides.from_manifest({**MANIFEST, "active_from": "2026-12-14"}, TODAY)
    assert g.active_until == date(2026, 12, 24), "active_days count from the day it opens"
    assert [g.live(date(2026, 12, d)) for d in (13, 14, 24, 25)] == [False, True, True, False]
    with pytest.raises(guides.GuideError):
        guides.from_manifest({**MANIFEST, "active_from": "2026-12-14", "until": "2026-12-01"}, TODAY)
    con = db.connect(tmp_path / "l.db")
    db.migrate(con)
    guides.save(con, g)
    assert guides.all_guides(con)[0].active_from == date(2026, 12, 14)
    core = Core({"~Guide::QM-LinAlg::1 Experiments": 5}, held={})
    out = asyncio.run(guides.sync(con, core, TODAY, TZ, walks=True))  # type: ignore[arg-type]
    assert out["built"] == {} and out["removed"] == {"~Guide::QM-LinAlg::1 Experiments": 7}


class Core:
    """Decks by name; `held` says which filtered deck holds a section's cards; `empty` sections match nothing."""

    def __init__(self, decks: dict[str, int], held: dict[str, str], empty: set[str] = frozenset()) -> None:  # type: ignore[assignment]
        self.decks = dict(decks)
        self.held = held
        self.empty = set(empty)
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((tool, arguments))
        if tool == "anki_decks_list":
            return {"items": [{"name": n, "id": i} for n, i in self.decks.items()], "has_more": False}
        if tool == "anki_cards_search":
            q = arguments["query"]
            if "deck:filtered -" in q:
                holders = [d for tag, d in self.held.items() if tag in q and d in self.decks]
                return {"items": [{"deck_id": self.decks[d]} for d in holders], "has_more": False}
            return {"total": 0 if any(e in q for e in self.empty) else 4}
        if tool == "anki_filtered_decks_remove":
            self.decks.pop(arguments["name"], None)
            return {"result": {"returned_cards": 7}}
        if tool == "anki_filtered_decks_upsert":
            name = arguments["name"]
            self.decks.setdefault(name, len(self.decks) + 100)
            self.decks.setdefault(name.rsplit("::", 1)[0], len(self.decks) + 100)
            return {"result": {"cards": 4}}
        return {"state": "committed"}


def guide_con(tmp_path: Any, **extra: Any) -> Any:
    con = db.connect(tmp_path / "g.db")
    db.migrate(con)
    con.execute("INSERT INTO exam (course, kind, title, starts_at, lectures, confirmed) VALUES (?, ?, ?, ?, ?, ?)",
                ("MATH309", "exam", "Final Exam", "2026-12-10T08:00:00-06:00", "[3]", 1))
    con.execute("INSERT INTO exam (course, kind, title, starts_at, lectures, confirmed) VALUES (?, ?, ?, ?, ?, ?)",
                ("PHYS207", "exam", "Exam III", "2026-11-18T10:20:00-06:00", "[10]", 1))
    guides.save(con, guides.from_manifest({**MANIFEST, **extra}, TODAY))
    return con


def test_sync_takes_cards_from_far_exams_but_not_near_ones(tmp_path: Any) -> None:
    con = guide_con(tmp_path, uncap=False)
    core = Core({"~Exam::MATH309-Final-Exam": 1, "~Exam::PHYS207-Exam-III::4 Induction": 2, "~Walk::Due": 3},
                held={"nid:1,3": "~Exam::MATH309-Final-Exam", "s2": "~Exam::PHYS207-Exam-III::4 Induction"},
                empty={"qm-linalg::s2"})
    out = asyncio.run(guides.sync(con, core, TODAY, TZ, walks=False, run="-r1"))  # type: ignore[arg-type]
    assert out["released"] == {"~Exam::MATH309-Final-Exam": 7}
    assert out["built"] == {"~Guide::QM-LinAlg::1 Experiments": 4, "~Guide::QM-LinAlg::2 Vectors": 0}
    keys = [a["idempotency_key"] for t, a in core.calls if "idempotency_key" in a]
    assert all(k.endswith("2026-11-15-r1") or "-r1-" in k for k in keys), keys
    assert not any(t == "anki_deck_limits_update" for t, _ in core.calls), "a guide can still opt out with uncap: false"


EXAM_SET: dict[str, Any] = {
    "slug": "phys207-exam3", "title": "PHYS 207 Exam III", "deck": "PHYS207-Exam-III", "courses": ["PHYS207"],
    "exam": "~Exam::PHYS207-Exam-III", "sections": [{"n": 1, "name": "Charges in B", "page": 4}]}


def test_an_exam_set_is_filed_like_a_guide_but_its_decks_are_the_exams(tmp_path: Any) -> None:
    g = guides.from_manifest(EXAM_SET, TODAY)
    assert g.root == "~Exam::PHYS207-Exam-III" and not g.builds
    assert g.section_deck(g.sections[0]) == "~Exam::PHYS207-Exam-III::1 Charges in B"
    with pytest.raises(guides.GuideError):
        guides.from_manifest({**EXAM_SET, "exam": "~Exam::PHYS207-Exam-III::1 Charges in B"}, TODAY)
    con = guide_con(tmp_path)
    guides.save(con, g)
    back = guides.load(con, "phys207-exam3")
    assert back is not None and back.exam == g.exam
    core = Core({"~Exam::PHYS207-Exam-III::1 Charges in B": 5}, held={"phys207-exam3": "~Exam::PHYS207-Exam-III"})
    out = asyncio.run(guides.sync(con, core, TODAY, TZ, walks=True))  # type: ignore[arg-type]
    assert set(out["built"]) == {"~Guide::QM-LinAlg::1 Experiments", "~Guide::QM-LinAlg::2 Vectors"}
    assert out["uncapped"] == ["~Guide::QM-LinAlg"], "the exam's own decks are exam_decks' to build and lift"
    assert "~Exam::PHYS207-Exam-III::1 Charges in B" in core.decks, "never removed by a guide build"


def test_coverage_lists_each_section_decks_whole_membership(tmp_path: Any) -> None:
    from mnemosyne.schedule.exam_decks import Section, Sections

    con = guide_con(tmp_path)
    g = guides.from_manifest(EXAM_SET, TODAY)
    spec = {"~Exam::PHYS207-Exam-III": Sections((Section("1 Charges in B", "tag:x", (42,)),))}
    q = guides.member_queries(con, g, spec)
    assert q == [("~Exam::PHYS207-Exam-III::1 Charges in B",
                  "((tag:x) (tag:course::phys207::l10*) -is:suspended) OR (nid:42 -is:suspended)"),
                 ("~Exam::PHYS207-Exam-III::2 Other", "(tag:course::phys207::l10*) -is:suspended")]
    qm = guides.member_queries(con, guides.from_manifest(MANIFEST, TODAY), {})
    assert qm[0] == ("~Guide::QM-LinAlg::1 Experiments", "(nid:1,3 OR tag:src::guide::qm-linalg::s1) -is:suspended")

    class Cards:
        """Cards 1-3 match section 1 (2 and 3 are one cloze note); 3 and 4 match the rest of the lectures."""
        async def call(self, tool: str, a: dict[str, Any]) -> dict[str, Any]:
            if tool == "anki_cards_search":
                ids = [1, 2, 3] if "tag:x" in a["query"] else [3, 4]
                return {"items": [{"id": i} for i in ids], "has_more": False}
            note = {1: 10, 2: 20, 3: 20, 4: 40}[a["card_id"]]
            return {"id": a["card_id"], "note_id": note, "fields": [{"name": "Front", "value": f"q{note}"},
                                                                     {"name": "Back", "value": "a"}]}

    out = asyncio.run(guides.coverage(Cards(), con, g, spec))  # type: ignore[arg-type]
    assert [(s["deck"], [c["note_id"] for c in s["cards"]]) for s in out] == [
        ("~Exam::PHYS207-Exam-III::1 Charges in B", [10, 20]), ("~Exam::PHYS207-Exam-III::2 Other", [40])], \
        "a card goes to the first section that matches; a note shows once"


def test_sync_uncaps_by_default_and_removes_decks_of_ended_guides(tmp_path: Any) -> None:
    con = guide_con(tmp_path)
    core = Core({"~Guide::Old::1 Gone": 9}, held={})
    out = asyncio.run(guides.sync(con, core, TODAY, TZ, walks=True))  # type: ignore[arg-type]
    assert out["uncapped"] == ["~Guide::QM-LinAlg"]
    assert out["removed"] == {"~Guide::Old::1 Gone": 7}
    core.calls.clear()
    out = asyncio.run(guides.sync(con, core, date(2026, 11, 26), TZ, walks=True))  # type: ignore[arg-type]
    assert set(out["removed"]) == {"~Guide::QM-LinAlg::1 Experiments", "~Guide::QM-LinAlg::2 Vectors"}, \
        "past active_until: its decks go, their cards home"


class Paperless:
    def __init__(self, known: dict[str, int]) -> None:
        self.known = dict(known)
        self.uploads: list[dict[str, Any]] = []
        self.trashed: list[int] = []
        self.status: tuple[str, int | None, str] = ("success", 600, "")

    async def tag_id(self, name: str, create: bool = False) -> int | None:
        if name not in self.known and create:
            self.known[name] = 900 + len(self.known)
        return self.known.get(name)

    document_type_id = tag_id
    correspondent_id = tag_id

    async def upload(self, pdf: bytes, filename: str, title: str, tags: list[int], document_type: int | None,
                     correspondent: int | None = None) -> str:
        self.uploads.append({"title": title, "tags": tags, "type": document_type, "author": correspondent})
        return "task-1"

    async def task(self, task_id: str) -> tuple[str, int | None, str]:
        return self.status

    async def set_tags(self, doc_id: int, tags: list[int], document_type: int | None = None) -> None:
        self.final = (doc_id, sorted(tags))
        self.final_type = document_type


def test_file_tags_it_as_an_ai_guide(monkeypatch: pytest.MonkeyPatch) -> None:
    from mnemosyne import pipeline

    class T:
        courses: ClassVar[dict[int, str]] = {40: "NUEN201", 4: "MATH309", 41: "PHYS207"}
        semester = 45
        done, error = 46, 47

    async def tags(_: Any) -> Any:
        return T()

    monkeypatch.setattr(pipeline, "tags", tags)
    p = Paperless({"physics": 17, "math": 18})
    svc = type("Svc", (), {"paperless": p})()
    g = guides.from_manifest(MANIFEST, TODAY)
    out = asyncio.run(guides.file(svc, g, b"%PDF-1.7"))
    sent = p.uploads[0]
    assert out == {"document": 600, "unchanged": False, "replaced": []}
    assert sent["title"] == "Guide - QM as linear algebra"
    assert {4, 40, 45, 17, 18, p.known["ai-generated"], p.known["mnemosyne-guide"]} == set(sent["tags"]), \
        "courses, semester, the subject tags Paperless has (an unknown one is skipped), and the AI tags"
    assert sent["type"] == p.known["Guide"] and sent["author"] == p.known["Claude"]
    assert p.final == (600, sorted(sent["tags"])), "auto-matched tags are dropped after consumption"
    assert p.final_type == p.known["Guide"], "and the type set again: auto-matching typed an exam set as Exam"

    p.status = ("failure", None, "Not consuming g.pdf: It is a duplicate of Guide - QM (#577).")
    assert asyncio.run(guides.file(svc, g, b"%PDF-1.7"))["document"] == 577, "the same file again changes nothing"


def test_file_replaces_the_old_copy(monkeypatch: pytest.MonkeyPatch) -> None:
    from dataclasses import replace

    from mnemosyne import pipeline

    class T:
        courses: ClassVar[dict[int, str]] = {40: "NUEN201"}
        semester, done, error = 45, 46, 47

    async def tags(_: Any) -> Any:
        return T()

    moved: list[tuple[int, list[int]]] = []

    async def replace_copies(_: Any, new: Doc, olds: list[Doc], pipeline_tags: set[int]) -> str:
        moved.append((new.id, [o.id for o in olds]))
        return new.title

    monkeypatch.setattr(pipeline, "tags", tags)
    monkeypatch.setattr(pipeline, "replace_copies", replace_copies)
    p = Paperless({})

    async def document(doc_id: int) -> Doc:
        return Doc(doc_id, "Guide - QM", frozenset(), 3, "")

    p.document = document  # type: ignore[attr-defined]
    svc = type("Svc", (), {"paperless": p})()
    g = replace(guides.from_manifest(MANIFEST, TODAY), doc_id=577)
    out = asyncio.run(guides.file(svc, g, b"%PDF-1.7"))
    assert out["replaced"] == [577] and moved == [(600, [577])]


def test_sync_without_release_takes_only_free_cards(tmp_path: Any) -> None:
    con = guide_con(tmp_path)
    core = Core({"~Exam::MATH309-Final-Exam": 1}, held={"nid:1,3": "~Exam::MATH309-Final-Exam"})
    out = asyncio.run(guides.sync(con, core, TODAY, TZ, walks=False, release=False))  # type: ignore[arg-type]
    assert out["released"] == {} and "~Exam::MATH309-Final-Exam" in core.decks, \
        "until Aman widens invariant 9's exception, no other deck gives up its cards"
