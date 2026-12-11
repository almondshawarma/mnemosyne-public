"""Study materials (materials.py): what a Paperless document is, which exam it's for, and which sheet a button opens."""
from __future__ import annotations

import asyncio
import json
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from mnemosyne import materials as m

MIGRATIONS = Path(m.__file__).parent / "ledger" / "migrations"
STUDY_ID, EXAM_ID = 7, 8
FIELDS = {m.STUDY_FIELD: {"id": STUDY_ID, "name": "Study", "data_type": "select",
                          "extra_data": {"select_options": [{"id": f"o{i}", "label": r} for i, r in enumerate(m.ROLES)]}},
          m.EXAM_FIELD: {"id": EXAM_ID, "name": "Exam", "data_type": "string"}}
TYPES = {1: "Lecture", 14: "Reference", 17: "Exam", 21: "Guide"}
TAGS = {41: "PHYS-207", 4: "MATH-309", 43: "PHYS-221", 231: "PHYS-206", 50: "ai-generated", 45: "Fall-26"}


def opt(role: str) -> str:
    return f"o{m.ROLES.index(role)}"


@pytest.fixture()
def con() -> sqlite3.Connection:
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE exam (id INTEGER PRIMARY KEY, course TEXT, kind TEXT, title TEXT, starts_at TEXT)")
    c.execute("CREATE TABLE guide (slug TEXT, doc_id INTEGER, courses TEXT, sections TEXT, exam TEXT)")
    c.execute("CREATE TABLE exam_material (doc_id INTEGER PRIMARY KEY, exam_id INTEGER, course TEXT, kind TEXT)")
    for name in ("0035_study_material.sql", "0036_study_material_outline.sql"):
        c.executescript((MIGRATIONS / name).read_text(encoding="utf-8"))
    c.executemany("INSERT INTO exam VALUES (?, ?, 'exam', ?, ?)", [
        (5, "PHYS207", "Exam I", "2026-10-01T08:00:00-05:00"), (14, "PHYS207", "Exam II", "2026-10-22T08:00:00-05:00"),
        (22, "PHYS207", "Exam III", "2026-11-12T08:00:00-06:00"), (30, "PHYS207", "Final Exam", "2026-12-09T08:00:00-06:00"),
        (23, "MATH309", "Exam II", "2026-11-11T08:00:00-06:00"), (29, "MATH309", "Final Exam", "2026-12-08T08:00:00-06:00"),
        (32, "PHYS221", "Final Exam", "2026-12-09T15:30:00-06:00")])
    return c


def doc(i: int, title: str, type_id: int | None, tags: list[int], added: str = "2026-12-01T10:00:00Z",
        role: str | None = None, exam: str | None = None, versions: int = 1) -> dict[str, Any]:
    cf: list[dict[str, Any]] = []
    if role:
        cf.append({"field": STUDY_ID, "value": opt(role)})
    if exam:
        cf.append({"field": EXAM_ID, "value": exam})
    return {"id": i, "title": title, "document_type": type_id, "tags": tags, "added": added, "modified": added,
            "custom_fields": cf, "page_count": 2, "versions": [{"id": i}] * versions}


def classify(con: sqlite3.Connection, d: dict[str, Any], own: set[str] | None = None) -> dict[str, Any] | None:
    return m.classify(d, tag_names=TAGS, type_names=TYPES, fields=FIELDS, exams=m.exams_by_course(con),
                      own=own if own is not None else {"MATH309"}, guides=m.guide_rows(con), prep=m.prep_rows(con))


@pytest.mark.parametrize(("title", "doc_type", "own", "role"), [
    ("PHYS 206 · Comprehensive Exam · Formula Chart", "Reference", False, "formula-sheet"),
    ("PHYS 207 Exam II Formula Sheet", "Reference", False, "formula-sheet"),
    ("EquationSheet_ExamComprehensive", "Reference", False, "formula-sheet"),
    ("PHYS 221 Final Formula Sheet Explained", "Reference", False, "reference"),
    ("NUEN 201 Final Formula Sheet", "Reference", True, "cheat-sheet"),
    ("NUEN 201 Exam 2 Reference Sheet", "Reference", True, "cheat-sheet"),
    ("Math 251 Final Cheatsheet", "Reference", False, "cheat-sheet"),
    ("ENGR102_F25_Not-a-cheat-sheet", "Reference", False, "cheat-sheet"),
    ("MEEN 221 Final Morning-of Sheet", "Reference", False, "cram-sheet"),
    ("PHYS 221 Exam 3 Cram Sheet", "Reference", False, "cram-sheet"),
    ("PHYS 206 · Exam 3 · Practice Exams · KEY Spring ‘26", "Exam", False, "key"),
    ("CHEM 107 · Exam 3 · Fall-2025-CHEM-107-Mock-Final-Exam", "Exam", False, "practice"),
    ("MATH 251 · Exam 2 · Fall2025_M251_Exam2_Review", "Assignment", False, "review"),
    ("NUEN 201 L14 - Exam 2 Review", "Lecture", False, "review"),
    ("MEEN 221 L25 - Dry Friction Review", "Lecture", False, None),
    ("MEEN 221 L32 - Equations of Motion", "Lecture", False, None),
    ("PHYS 207 Exam 03", "Exam", False, None),            # graded work is found by type, not title
    ("Your ICICI Bank Deposit confirmation advice", "Reference", False, None),
    ("PHYS 207 Exam II Formula Sheet", "Invoice", False, None),
])
def test_role_from_title(title: str, doc_type: str, own: bool, role: str | None) -> None:
    assert m.role_from_title(title, doc_type, own) == role


@pytest.mark.parametrize(("text", "hint"), [
    ("Final", ("final", None)), ("PHYS 206 · Comprehensive Exam · Formula Chart", ("final", None)),
    ("Exam II", ("number", 2)), ("Formula Sheet PHYS 221 Exam 2", ("number", 2)), ("PHYS 207 Exam 03", ("number", 3)),
    ("2", ("number", 2)), ("III", ("number", 3)), ("Midterm 1", ("number", 1)), ("Cram sheet", None), (None, None),
])
def test_exam_hint(text: str | None, hint: tuple[str, int | None] | None) -> None:
    assert m.exam_hint(text) == hint


def test_which_exam(con: sqlite3.Connection) -> None:
    exams = m.exams_by_course(con)["PHYS207"]
    assert m.match_exam(exams, ("final", None), "2026-08-01")
    assert m.match_exam(exams, ("number", 2), None).title == "Exam II"       # type: ignore[union-attr]
    assert m.match_exam(exams, None, "2026-10-10T00:00:00Z").title == "Exam II"   # type: ignore[union-attr]
    assert m.match_exam(exams, None, "2026-10-10", graded=True) is None
    assert m.match_exam(exams, None, "2027-01-10") is None


def test_the_field_wins_and_says_the_exam(con: sqlite3.Connection) -> None:
    row = classify(con, doc(700, "Sheet from Canvas", 14, [41], role="formula-sheet", exam="Final"))
    assert row is not None and (row["role"], row["source"], row["exam_id"]) == ("formula-sheet", "field", 30)
    # a title says formula sheet, the field says it's a reference (the explained one): the field wins
    row = classify(con, doc(701, "PHYS 207 Final Formula Sheet", 14, [41], role="reference"))
    assert row is not None and row["role"] == "reference" and row["exam_id"] == 30


def test_titles_alone_from_past_semesters(con: sqlite3.Connection) -> None:
    row = classify(con, doc(231, "PHYS 206 · Comprehensive Exam · Formula Chart", 14, [231], "2026-08-07T00:00:00Z"))
    assert row is not None and (row["course"], row["role"], row["exam_id"]) == ("PHYS206", "formula-sheet", None)
    assert row["label"] == "Comprehensive Exam · Formula Chart"


def test_graded_work_and_its_exam(con: sqlite3.Connection) -> None:
    row = classify(con, doc(628, "PHYS 207 Exam 03", 17, [41, 45], "2026-12-01T00:00:00Z"))
    assert row is not None and (row["role"], row["exam_id"]) == ("graded", 22)
    assert classify(con, doc(1, "PHYS 207 L05 - Gauss", 1, [41])) is None


def test_guides_and_prep(con: sqlite3.Connection) -> None:
    con.execute("INSERT INTO guide VALUES ('phys207-final', 591, '[\"PHYS207\"]', ?, '~Exam::PHYS207-Final-Exam')",
                (json.dumps([{"n": 1, "name": "Gauss", "page": 4}]),))
    con.execute("INSERT INTO guide VALUES ('phys207-exam3', 587, '[\"PHYS207\"]', '[]', '~Exam::PHYS207-Exam-III')")
    con.execute("INSERT INTO exam_material VALUES (563, 23, 'MATH309', 'review')")
    con.execute("INSERT INTO exam_material VALUES (600, 29, 'MATH309', 'sheet')")
    g = classify(con, doc(591, "Guide - PHYS 207 Final: Electricity and Magnetism, End to End (review guide, …)", 21, [41, 50]))
    assert g is not None and (g["role"], g["exam_id"], g["ai"]) == ("study-set", 30, 1)
    assert json.loads(g["sections_json"]) == [{"n": 1, "name": "Gauss", "page": 4}]
    g3 = classify(con, doc(587, "Guide - PHYS 207 Exam III: Magnetism", 21, [41]))
    assert g3 is not None and g3["exam_id"] == 22
    r = classify(con, doc(563, "MATH 309 - Exam II Review", 1, [4]))
    assert r is not None and (r["role"], r["source"], r["exam_id"]) == ("review", "prep", 23)
    s = classify(con, doc(600, "MATH 309 Final Formula Sheet", 17, [4]))
    assert s is not None and s["role"] == "cheat-sheet"        # MATH 309's own sheet: prep's "sheet" is his


def items(con: sqlite3.Connection, docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    for d in docs:
        row = classify(con, d)
        assert row is not None
        con.execute("INSERT INTO study_material (doc_id, course, exam_id, role, source, title, label, doc_type, ai,"
                    " pages, versions, sections_json, added, modified, synced_at) VALUES (:doc_id, :course, :exam_id,"
                    " :role, :source, :title, :label, :doc_type, :ai, :pages, :versions, :sections_json, :added,"
                    " :modified, 'now')", row)
    return [m.item(r, P(), {30: "Final Exam", 22: "Exam III", 29: "Final Exam"}) for r in m.rows(con)]


class P:
    def preview(self, doc_id: int) -> str:
        return f"http://p/api/documents/{doc_id}/preview/"

    def link(self, doc_id: int) -> str:
        return f"http://p/documents/{doc_id}/details"


def test_the_sheet_button(con: sqlite3.Connection) -> None:
    got = items(con, [doc(10, "PHYS 207 Exam III Formula Sheet", 14, [41], "2026-11-01T00:00:00Z", role="formula-sheet"),
                      doc(11, "PHYS 207 Final Cram Sheet", 14, [41, 50], "2026-12-01T00:00:00Z", role="cram-sheet")])
    sheet = m.pick_sheet(got, 30, own=False)        # no Final sheet yet: Exam III's, marked so
    assert sheet is not None and sheet["doc"] == 10 and sheet["why"].startswith("Exam III's sheet")
    assert (m.pick_cram(got, 30) or {}).get("doc") == 11 and m.pick_cram(got, 22) is None
    got = items(con, [doc(12, "PHYS 207 Final Formula Sheet", 14, [41], "2026-12-02T00:00:00Z", role="formula-sheet")])
    assert (m.pick_sheet(got, 30, own=False) or {}).get("doc") == 12
    assert got[0]["url"] == "http://p/api/documents/12/preview/"


def test_no_sheet_for_the_final_falls_back_to_the_latest_exams(con: sqlite3.Connection) -> None:
    # Exam I's sheet was filed last (newest), but Exam III is the latest exam: its sheet stands in for the final
    items(con, [doc(13, "PHYS 207 Exam III Formula Sheet", 14, [41], "2026-12-01T00:00:00Z", role="formula-sheet"),
                doc(14, "PHYS 207 Exam I Formula Sheet", 14, [41], "2026-12-02T00:00:00Z", role="formula-sheet")])
    out = m.for_course(con, P(), "PHYS207", 30, False, {5: "Exam I", 22: "Exam III", 30: "Final Exam"})
    assert out["sheet"]["doc"] == 13 and out["sheet"]["why"].startswith("Exam III's sheet")


def test_own_sheet_courses_open_his_sheet(con: sqlite3.Connection) -> None:
    got = items(con, [doc(20, "MATH 309 Final Cheat Sheet", 14, [4], role="cheat-sheet", exam="Final")])
    sheet = m.pick_sheet(got, 29, own=True)
    assert sheet is not None and sheet["doc"] == 20 and sheet["why"] == "your sheet"
    assert m.pick_sheet(got, 29, own=False) is None


def test_for_course_splits_this_exam_from_the_rest(con: sqlite3.Connection) -> None:
    items(con, [doc(30, "PHYS 207 Final Cram Sheet", 14, [41], role="cram-sheet", exam="Final"),
                doc(31, "PHYS 207 Exam 03", 17, [41]),
                doc(32, "PHYS 207 Exam III Cram Sheet", 14, [41], role="cram-sheet", exam="Exam III")])
    out = m.for_course(con, P(), "PHYS207", 30, False, {30: "Final Exam", 22: "Exam III"})
    assert [g["role"] for g in out["groups"]] == ["cram-sheet"]
    assert [(g["role"], [i["doc"] for i in g["items"]]) for g in out["earlier"]] == [("cram-sheet", [32]), ("graded", [31])]


def test_same_material_is_found_for_a_new_version(con: sqlite3.Connection) -> None:
    items(con, [doc(40, "MATH 309 Final Cheat Sheet", 14, [4], role="cheat-sheet", exam="Final")])
    assert m.find_same(con, "MATH309", "cheat-sheet", 29, "math 309 final  cheat-sheet") == 40
    assert m.find_same(con, "MATH309", "cheat-sheet", 23, "MATH 309 Final Cheat Sheet") is None
    assert m.find_same(con, "MATH309", "cram-sheet", 29, "MATH 309 Final Cheat Sheet") is None


def test_linked_docs() -> None:
    text = ("Work §3 http://p/api/documents/627/preview/#page=12 then the sheet http://p/documents/640/details "
            "and /documents/12/")
    assert m.linked_docs(text) == [(627, 12), (640, None), (12, None)]


class FakePaperless(P):
    def __init__(self, docs: list[dict[str, Any]]) -> None:
        self.docs = docs
        self.read: list[int] = []

    async def raw_documents(self, **q: Any) -> list[dict[str, Any]]:
        out = self.docs
        if "custom_fields__id__in" in q:
            out = [d for d in out if d["custom_fields"]]
        if "document_type__id" in q:
            out = [d for d in out if d["document_type"] == q["document_type__id"]]
        if "title__icontains" in q:
            out = [d for d in out if q["title__icontains"] in d["title"].lower()]
        if "id__in" in q:
            out = [d for d in out if d["id"] in q["id__in"]]
        return out

    async def custom_field(self, name: str, data_type: str, options: list[str] | None = None) -> dict[str, Any]:
        return FIELDS[name]

    async def document_type_id(self, name: str, create: bool = False) -> int | None:
        return {v: k for k, v in TYPES.items()}.get(name)

    async def tag_id(self, name: str, create: bool = False) -> int | None:
        return {v: k for k, v in TAGS.items()}.get(name)

    async def pdf(self, doc_id: int) -> bytes:
        self.read.append(doc_id)
        return booklet()


def test_sync_rebuilds_and_drops_what_left(con: sqlite3.Connection) -> None:
    docs = [doc(50, "PHYS 207 Final Formula Sheet", 14, [41], role="formula-sheet"),
            doc(51, "PHYS 207 Exam 03", 17, [41]),
            doc(52, "PHYS 207 L05 - Gauss", 1, [41]),
            doc(53, "Your ICICI Bank Deposit confirmation advice", 14, [])]
    fake = FakePaperless(docs)

    async def names(kind: str) -> dict[int, str]:
        return TAGS if kind == "tags" else TYPES

    first = asyncio.run(m.sync(con, fake, {"courses": []}, names))
    assert first == {"materials": 2, "added": 2, "dropped": 0, "outlines": 2}
    again = asyncio.run(m.sync(con, fake, {"courses": []}, names))   # nothing changed: no PDF is read again
    assert again == {"materials": 2, "added": 0, "dropped": 0, "outlines": 0} and sorted(fake.read) == [50, 51]
    assert [e["title"] for e in m.rows(con, "PHYS207")[0]["outline"]][:2] == ["Review Guide", "1 Coulomb"]
    docs[0]["modified"] = "2026-12-03T00:00:00Z"                     # a new version: its outline is read again
    assert asyncio.run(m.sync(con, fake, {"courses": []}, names))["outlines"] == 1
    fake.docs = docs[1:]                                   # the sheet was trashed in Paperless
    assert asyncio.run(m.sync(con, fake, {"courses": []}, names))["dropped"] == 1
    assert [r["doc_id"] for r in m.rows(con)] == [51]


class VersionPaperless:
    """Only what `file` touches when it adds a version to document 70."""

    def __init__(self, newest: bytes) -> None:
        import hashlib
        self.versions = [{"id": 70, "added": "2026-12-01T10:00:00Z", "checksum": hashlib.sha256(b"old").hexdigest()},
                         {"id": 71, "added": "2026-12-02T10:00:00Z", "checksum": hashlib.sha256(newest).hexdigest()}]
        self.sent: list[bytes] = []

    async def raw_document(self, doc_id: int) -> dict[str, Any]:
        return {"id": doc_id, "versions": self.versions}

    async def new_version(self, doc_id: int, pdf: bytes, filename: str, label: str | None = None) -> str:
        self.sent.append(pdf)
        return "t1"

    async def task(self, task_id: str) -> tuple[str, int | None, str]:
        return "success", None, ""


def test_a_repeat_of_the_newest_version_changes_nothing(con: sqlite3.Connection) -> None:
    fake = VersionPaperless(newest=b"v2")
    same = asyncio.run(m.file(fake, con, {}, b"v2", "s.pdf", course="MATH309", role="cheat-sheet", title="t", doc_id=70))
    assert same == {"document": 70, "version": False, "unchanged": True} and fake.sent == []
    # an older version sent again is a revert: it becomes the newest
    back = asyncio.run(m.file(fake, con, {}, b"old", "s.pdf", course="MATH309", role="cheat-sheet", title="t", doc_id=70))
    assert back["version"] is True and fake.sent == [b"old"]


def booklet() -> bytes:
    """A four-page PDF with a set's bookmarks: the guide part (two sections), then Solutions."""
    import pymupdf  # pyright: ignore[reportMissingTypeStubs]

    doc: Any = pymupdf.open()
    for _ in range(4):
        doc.new_page()
    doc.set_toc([[1, "Review Guide", 1], [2, "1 Coulomb", 2], [2, "2  Gauss\nand conductors", 3], [1, "Solutions", 4]])
    return bytes(doc.tobytes())


def test_outline_and_jumps() -> None:
    toc = m.outline(booklet())
    assert toc[2] == {"level": 2, "title": "2 Gauss and conductors", "page": 3}
    assert m.outline(b"not a pdf") == []
    # no guide sections: the parts
    assert [j["name"] for j in m.jumps([], toc)] == ["Solutions"]          # page 1 is what the button opens
    # a guide's sections, then the parts after them
    secs = [{"n": 1, "name": "Coulomb", "page": 2}, {"n": 2, "name": "Gauss", "page": 3}]
    assert [(j["name"], j["page"]) for j in m.jumps(secs, toc)] == [("§1 Coulomb", 2), ("§2 Gauss", 3), ("Solutions", 4)]
    # one part only: its sections
    one = [e for e in toc if e["title"] != "Solutions"]
    assert [j["page"] for j in m.jumps([], one)] == [2, 3]
