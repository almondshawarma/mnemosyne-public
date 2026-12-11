"""Study materials (Aman, 2026-12-02): every document he studies from, found in Paperless by rules rather than by
hand, so /study (and any Claude, through GET /study/materials) puts the right sheet in his hand for any exam, in any
semester, with no list to keep up.

**Paperless is the source.** A document is a study material when, in this order (the first that applies wins):

1. its **`Study`** custom field says what it is. scripts/study_file.py sets it, Claude sets it when filing, and
   Aman can set it in Paperless's UI. Its optional **`Exam`** field ("Final", "Exam II", "2") says which exam;
2. it's a guide filed for an exam (the `guide` table): a study set, with its sections;
3. it's prep material the poller attached to an exam (`exam_material`: sheet → formula sheet, practice, key, review);
4. its title says so. Earlier semesters were filed this way ("PHYS 206 · Comprehensive Exam · Formula Chart",
   "… Practice Exams · KEY"), on Reference, Exam, and Assignment documents, plus lectures titled as an exam review;
5. it's a returned exam or quiz (type Exam, not practice, review, or key): graded work.

**Roles** (`ROLES`; the field's options): formula-sheet is the sheet the course hands out in the room. cheat-sheet is
his own carry-in sheet, where the course allows one (courses.yaml `exam.sheet: own`; a sheet titled "formula" or
"reference" in such a course is his). cram-sheet is a last look, never carried in. study-set is a review guide or
exam set. practice is a practice, mock, or past exam; key is its solutions. review is a professor's review.
reference is anything else to keep at hand (tables, a provided sheet explained line by line). graded is derived only.

**Which exam:** the `Exam` field, else what the source says (a guide's exam deck, exam_material's exam), else the
title ("Final"/"Comprehensive" → the course's final; "Exam 2"/"Exam II"/"Midterm 2" → that one), else, for anything
but graded work, the course's next exam on or after the day it was filed.

**The sheet button** (`pick_sheet`): the formula sheet for that exam; else, where the course allows his own, his
cheat sheet for it; else the formula sheet of the course's latest exam (a final's sheet is often the
midterms' combined), labelled so; else none. **The cram button:** the newest cram sheet for that exam.

**Updating in place** uses Paperless 3's versions: a new version keeps the document's id, title, fields, and notes,
and the preview link serves the newest, so every link here and in cards keeps working. Aman can press "Upload new
version" in Paperless, or run `scripts/study_file.py file` (which finds the document by course, role, exam, and
title) or `version`. A document sent as a separate copy instead still works: the newest one wins the buttons.

`sync` rebuilds the Ledger's `study_material` from Paperless on every poll (5 minutes) and on POST /study/sync, so
a retitle, a new version, a changed field, or a trashed document shows within minutes. If Paperless can't be
reached, the last index stays.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol, cast

import structlog

from mnemosyne.ledger.db import now

log = structlog.get_logger()

ROLES = ("formula-sheet", "cheat-sheet", "cram-sheet", "study-set", "practice", "key", "review", "reference")
DERIVED = ("graded",)
ROLE_NAMES = {"formula-sheet": "Formula sheet", "cheat-sheet": "Your sheet", "cram-sheet": "Cram sheet",
              "study-set": "Study sets", "practice": "Practice", "key": "Keys and solutions", "review": "Reviews",
              "reference": "Reference", "graded": "Your graded work"}
ORDER = ("study-set", "cram-sheet", "formula-sheet", "cheat-sheet", "practice", "key", "review", "reference", "graded")
STUDY_FIELD, EXAM_FIELD = "Study", "Exam"
AI_TAG = "ai-generated"
TITLE_TYPES = ("Reference", "Exam", "Assignment", "Guide")    # where a title alone can make a study material
FILED_TYPE = "Reference"                                     # what study_file.py files new sheets as: never carded
COURSE_TAG = re.compile(r"^([A-Z]{4})-(\d{3})$")
COURSE_PREFIX = re.compile(r"^\s*(?:Guide\s*-\s*)?[A-Z]{4}\s?\d{3}\b\s*[·:\-–]?\s*", re.IGNORECASE)
FINAL = re.compile(r"\b(final|comprehensive)\b", re.IGNORECASE)
NUMBERED = re.compile(r"\b(?:exam|midterm|test)\s*0*(\d{1,2}|[IVX]{1,4})\b", re.IGNORECASE)
BARE = re.compile(r"^\s*0*(\d{1,2}|[IVX]{1,4})\s*$", re.IGNORECASE)
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6}
# word edges that also split on '_' and digits: filenames kept as titles ("Fall2025_M251_Exam2_Review")
A, Z = r"(?<![A-Za-z])", r"(?![A-Za-z])"
EXPLAINED = re.compile(A + r"explained" + Z, re.IGNORECASE)
CHEAT = re.compile(A + r"(cheat|crib)[\s_-]*sheet|cheatsheet", re.IGNORECASE)
CRAM = re.compile(A + r"cram" + Z + "|" + A + r"morning[\s_-]*of" + Z, re.IGNORECASE)
SHEET = re.compile(A + r"(formula|equation|reference)s?[\s_-]*(sheet|chart|booklet|card)|" + A + r"formula(e|s)" + Z
                   + r"|equationsheet", re.IGNORECASE)
KEY = re.compile(A + r"(keys?|solutions?|answers?)" + Z, re.IGNORECASE)
PRACTICE = re.compile(A + r"(practice|mock|sample|past[\s_-]+(final|exam))" + Z, re.IGNORECASE)
REVIEW = re.compile(A + r"review" + Z, re.IGNORECASE)
EXAM_REVIEW = re.compile(A + r"(exam|final|midterm).*" + A + r"review" + Z + "|" + A + r"review" + Z + r".*"
                         + A + r"(exam|final|midterm)" + Z, re.IGNORECASE)
PREP_ROLES = {"sheet": "formula-sheet", "practice": "practice", "key": "key", "review": "review"}
DOC_LINK = re.compile(r"/documents/(\d+)/(?:details|preview)?/?(?:#page=(\d+))?")


class PaperlessLike(Protocol):
    def preview(self, doc_id: int) -> str: ...
    def link(self, doc_id: int) -> str: ...
    async def raw_documents(self, **query: Any) -> list[dict[str, Any]]: ...
    async def custom_field(self, name: str, data_type: str, options: list[str] | None = None) -> dict[str, Any]: ...
    async def document_type_id(self, name: str, create: bool = False) -> int | None: ...
    async def tag_id(self, name: str, create: bool = False) -> int | None: ...
    async def pdf(self, doc_id: int) -> bytes: ...


@dataclass(frozen=True)
class Exam:
    id: int
    course: str
    title: str
    starts_at: str


# ---------- reading titles and fields (pure) ----------

def course_from(tag_names: list[str], title: str) -> str | None:
    """'PHYS-207' among its tags → PHYS207; else the title's 'PHYS 207'. Any semester's course, not just this one's."""
    codes = [f"{m[1]}{m[2]}" for t in tag_names if (m := COURSE_TAG.match(t))]
    if len(codes) == 1:
        return codes[0]
    m = re.search(r"\b([A-Z]{4})\s?(\d{3})\b", title)
    if m:
        return f"{m[1]}{m[2]}"
    return codes[0] if codes else None


def role_from_title(title: str, doc_type: str | None, own_sheet: bool) -> str | None:
    """What a title says a document is, or None. `own_sheet`: the course lets him carry in his own sheet, so a
    'formula/reference sheet' filed there is his."""
    if doc_type == "Lecture":       # a lecture counts only as an exam's review lecture
        return "review" if EXAM_REVIEW.search(title) else None
    if doc_type not in TITLE_TYPES:
        return None
    if CHEAT.search(title):
        return "cheat-sheet"
    if CRAM.search(title):
        return "cram-sheet"
    if SHEET.search(title):
        if EXPLAINED.search(title):
            return "reference"
        return "cheat-sheet" if own_sheet else "formula-sheet"
    if KEY.search(title):
        return "key"
    if PRACTICE.search(title):
        return "practice"
    if REVIEW.search(title):
        return "review"
    return None


def exam_hint(text: str | None) -> tuple[str, int | None] | None:
    """('final', None) | ('number', 2) | None, from an Exam field or a title."""
    if not text:
        return None
    if FINAL.search(text):
        return "final", None
    m = NUMBERED.search(text) or BARE.match(text)
    if m:
        raw = m[1].upper()
        return "number", int(raw) if raw.isdigit() else ROMAN.get(raw)
    return None


def exam_number(title: str) -> int | None:
    m = NUMBERED.search(title)
    if not m:
        return None
    raw = m[1].upper()
    return int(raw) if raw.isdigit() else ROMAN.get(raw)


def match_exam(exams: list[Exam], hint: tuple[str, int | None] | None, added: str | None,
               graded: bool = False) -> Exam | None:
    """The exam a document is for, among its course's exams (in date order). A final hint takes the final nearest
    after it was filed (else the last); a number takes that exam; no hint takes the next exam after it was filed,
    except for graded work, which only ever has a hint (it's the exam it was)."""
    day = (added or "")[:10]
    if hint is not None and hint[0] == "final":
        finals = [e for e in exams if FINAL.search(e.title)]
        later = [e for e in finals if e.starts_at[:10] >= day]
        return (later or finals[-1:] or [None])[0]
    if hint is not None and hint[1] is not None:
        return next((e for e in exams if exam_number(e.title) == hint[1]), None)
    if graded or not day:
        return None
    return next((e for e in exams if e.starts_at[:10] >= day), None)


def label_of(title: str) -> str:
    """'PHYS 207 Final Formula Sheet' → 'Final Formula Sheet'; 'Guide - PHYS 217 Final: The Practice Book (…)' →
    'Final: The Practice Book'."""
    out = COURSE_PREFIX.sub("", title).strip() or title
    out = re.sub(r"\s*\([^)]*\)?\s*$", "", out) if len(out) > 60 else out     # Paperless cuts titles at 128
    return out.strip(" ·-:")


def field_values(doc: dict[str, Any], fields: dict[str, dict[str, Any]]) -> tuple[str | None, str | None]:
    """The document's Study role and Exam text, from its custom fields (a select stores its option's id)."""
    study, exam = fields.get(STUDY_FIELD), fields.get(EXAM_FIELD)
    role = exam_text = None
    for f in cast(list[dict[str, Any]], doc.get("custom_fields") or []):
        if study is not None and int(f["field"]) == int(study["id"]) and f.get("value") not in (None, ""):
            options = {str(o["id"]): str(o["label"]) for o in
                       cast(list[dict[str, Any]], (study.get("extra_data") or {}).get("select_options") or [])}
            role = options.get(str(f["value"]))
        if exam is not None and int(f["field"]) == int(exam["id"]) and f.get("value") not in (None, ""):
            exam_text = str(f["value"])
    return (role if role in ROLES else None), exam_text


def option_id(field: dict[str, Any], label: str) -> str | None:
    extra = cast(dict[str, Any], field.get("extra_data") or {})
    options = cast(list[dict[str, Any]], extra.get("select_options") or [])
    return next((str(o["id"]) for o in options if str(o["label"]) == label), None)


# ---------- the index ----------

def exams_by_course(con: sqlite3.Connection) -> dict[str, list[Exam]]:
    cols = {r[1] for r in con.execute("PRAGMA table_info(exam)")}
    kind = " WHERE kind = 'exam'" if "kind" in cols else ""
    out: dict[str, list[Exam]] = {}
    for r in con.execute(f"SELECT id, course, title, starts_at FROM exam{kind} ORDER BY starts_at"):
        out.setdefault(str(r["course"]), []).append(Exam(int(r["id"]), str(r["course"]), str(r["title"]),
                                                         str(r["starts_at"])))
    return out


def own_sheet_courses(courses_yaml: dict[str, Any]) -> set[str]:
    return {str(c["code"]) for c in cast(list[dict[str, Any]], courses_yaml.get("courses") or [])
            if str(cast(dict[str, Any], c.get("exam") or {}).get("sheet") or "") == "own"}


def guide_rows(con: sqlite3.Connection) -> dict[int, dict[str, Any]]:
    """Guides filed for an exam, by document: their courses, exam deck, and sections."""
    try:
        rows = con.execute("SELECT doc_id, courses, sections, exam FROM guide WHERE doc_id IS NOT NULL").fetchall()
    except sqlite3.OperationalError:
        return {}
    return {int(r["doc_id"]): {"courses": json.loads(r["courses"] or "[]"), "exam": r["exam"],
                               "sections": json.loads(r["sections"] or "[]")} for r in rows}


def prep_rows(con: sqlite3.Connection) -> dict[int, dict[str, Any]]:
    try:
        rows = con.execute("SELECT doc_id, exam_id, course, kind FROM exam_material").fetchall()
    except sqlite3.OperationalError:
        return {}
    return {int(r["doc_id"]): dict(r) for r in rows}


def deck_exam(deck: str | None, exams: list[Exam]) -> Exam | None:
    """'~Exam::PHYS207-Final-Exam' → the course's final; '~Exam::PHYS207-Exam-III' → Exam III."""
    if not deck:
        return None
    return match_exam(exams, exam_hint(deck.split("::", 1)[-1].replace("-", " ")), None)


def classify(doc: dict[str, Any], *, tag_names: dict[int, str], type_names: dict[int, str],
             fields: dict[str, dict[str, Any]], exams: dict[str, list[Exam]], own: set[str],
             guides: dict[int, dict[str, Any]], prep: dict[int, dict[str, Any]]) -> dict[str, Any] | None:
    """One Paperless document → its study_material row, or None when it isn't one (pure)."""
    doc_id, title = int(doc["id"]), str(doc.get("title") or "")
    tags = [tag_names.get(int(t), "") for t in cast(list[Any], doc.get("tags") or [])]
    doc_type = type_names.get(int(doc["document_type"])) if doc.get("document_type") is not None else None
    guide, pre = guides.get(doc_id), prep.get(doc_id)
    course = course_from(tags, title)
    if guide is not None and guide["courses"]:
        course = str(guide["courses"][0]).upper()
    if course is None:
        return None
    field_role, field_exam = field_values(doc, fields)
    role = source = None
    if field_role:
        role, source = field_role, "field"
    elif guide is not None and guide.get("exam"):
        role, source = "study-set", "guide"
    elif pre is not None:
        role, source = PREP_ROLES.get(str(pre["kind"]), "review"), "prep"
        if role == "formula-sheet" and course in own:
            role = "cheat-sheet"
    elif (r := role_from_title(title, doc_type, course in own)) is not None:
        role, source = r, "title"
    elif doc_type == "Exam" and not (KEY.search(title) or PRACTICE.search(title) or REVIEW.search(title)):
        role, source = "graded", "graded"
    if role is None or source is None:
        return None
    course_exams = exams.get(course, [])
    added = str(doc.get("added") or "")
    exam: Exam | None = None
    if field_exam:
        exam = match_exam(course_exams, exam_hint(field_exam), added)
    elif source == "guide" and guide is not None:
        exam = deck_exam(guide.get("exam"), course_exams)
    elif source == "prep" and pre is not None and pre.get("exam_id") is not None:
        exam = next((e for e in course_exams if e.id == int(pre["exam_id"])), None)
    if exam is None and not field_exam:
        exam = match_exam(course_exams, exam_hint(title), added, graded=role == "graded")
    sections = [{"n": s.get("n"), "name": s.get("name") or s.get("title"), "page": s.get("page")}
                for s in cast(list[dict[str, Any]], (guide or {}).get("sections") or [])]
    versions = cast(list[Any], doc.get("versions") or [])
    return {"doc_id": doc_id, "course": course, "exam_id": exam.id if exam else None, "role": role,
            "source": source, "title": title, "label": label_of(title), "doc_type": doc_type,
            "ai": int(AI_TAG in tags), "pages": doc.get("page_count"), "versions": max(1, len(versions)),
            "sections_json": json.dumps(sections), "added": added or None,
            "modified": str(doc.get("modified") or "") or None}


async def fields_of(p: PaperlessLike) -> dict[str, dict[str, Any]]:
    """The Study and Exam custom fields, made (or given missing options) if needed."""
    return {STUDY_FIELD: await p.custom_field(STUDY_FIELD, "select", list(ROLES)),
            EXAM_FIELD: await p.custom_field(EXAM_FIELD, "string")}


def outline(pdf: bytes, max_level: int = 3, limit: int = 150) -> list[dict[str, Any]]:
    """A PDF's bookmarks (LaTeX's hyperref writes one per part and section): [{level, title, page}]."""
    import pymupdf  # pyright: ignore[reportMissingTypeStubs]

    try:
        doc: Any = pymupdf.open(stream=pdf, filetype="pdf")
        toc = cast(list[list[Any]], doc.get_toc(simple=True))
    except Exception:  # noqa: BLE001 - a PDF that won't open has no outline; the material still lists
        return []
    out = [{"level": int(lvl), "title": " ".join(str(title).split()), "page": int(page)}
           for lvl, title, page in toc if int(lvl) <= max_level and int(page) >= 1 and str(title).strip()]
    return out[:limit]


def jumps(sections: list[dict[str, Any]], toc: list[dict[str, Any]], limit: int = 20) -> list[dict[str, Any]]:
    """Where a material's chips open it: a guide's sections, then the parts after them (a set's solutions, its
    cram sheet); without sections, the outline's parts, or its sections when the whole file is one part."""
    top = [e for e in toc if e["level"] == 1]
    parts = top if len(top) > 1 else [e for e in toc if e["level"] == 2]
    if sections:
        last = max((int(s["page"]) for s in sections if s.get("page")), default=0)
        tail = [{"name": e["title"], "page": e["page"]} for e in top if len(top) > 1 and e["page"] > last]
        return [*({"name": f"§{s['n']} {s['name']}", "page": s.get("page")} for s in sections), *tail][:limit]
    return [{"name": e["title"], "page": e["page"]} for e in parts if e["page"] > 1][:limit]   # p. 1 is the button


async def read_outlines(p: PaperlessLike, wanted: dict[int, dict[str, Any]], kept: dict[int, tuple[str, str | None]],
                        budget: int) -> int:
    """Give each row its outline: kept from the last sync while Paperless's `modified` hasn't moved, else read
    from the PDF, at most `budget` per sync (the rest on the next poll). Returns how many were read."""
    read = 0
    for doc_id, row in wanted.items():
        old = kept.get(doc_id)
        if old is not None and old[1] is not None and old[1] == row["modified"]:
            row["outline_json"], row["outline_at"] = old
            continue
        row["outline_json"], row["outline_at"] = (old[0] if old else "[]"), None
        if read >= budget:
            continue
        read += 1
        try:
            row["outline_json"], row["outline_at"] = json.dumps(outline(await p.pdf(doc_id))), row["modified"]
        except Exception as e:  # noqa: BLE001 - Paperless busy or the file gone: the next poll tries again
            log.warning("study_outline_failed", doc=doc_id, error=str(e)[:200])
    return read


async def sync(con: sqlite3.Connection, p: PaperlessLike, courses_yaml: dict[str, Any],
               names: Callable[[str], Awaitable[dict[int, str]]], outlines: int = 25) -> dict[str, int]:
    """Rebuild study_material from Paperless. `names(kind)` maps ids to names for 'tags' and 'document_types'.
    Idempotent: the same Paperless gives the same rows. Reads up to `outlines` PDFs' bookmarks per run."""
    fields = await fields_of(p)
    tag_names, type_names = await names("tags"), await names("document_types")
    by_name = {v: k for k, v in type_names.items()}
    wanted: dict[int, dict[str, Any]] = {}
    listing = "id,title,tags,document_type,added,modified,custom_fields,page_count,versions"
    batches = [await p.raw_documents(custom_fields__id__in=[fields[STUDY_FIELD]["id"]], fields=listing)]
    for name in TITLE_TYPES:
        if name in by_name:
            batches.append(await p.raw_documents(document_type__id=by_name[name], fields=listing))
    if "Lecture" in by_name:
        batches.append(await p.raw_documents(document_type__id=by_name["Lecture"], title__icontains="review",
                                             fields=listing))
    guides, prep = guide_rows(con), prep_rows(con)
    known = set(guides) | set(prep)
    missing = [d for d in known if not any(int(x["id"]) == d for b in batches for x in b)]
    if missing:
        batches.append(await p.raw_documents(id__in=missing, fields=listing))
    exams, own = exams_by_course(con), own_sheet_courses(courses_yaml)
    for batch in batches:
        for doc in batch:
            row = classify(doc, tag_names=tag_names, type_names=type_names, fields=fields, exams=exams, own=own,
                           guides=guides, prep=prep)
            if row is not None:
                wanted[row["doc_id"]] = row
    kept = {int(r[0]): (str(r[1]), r[2]) for r in con.execute(
        "SELECT doc_id, outline_json, outline_at FROM study_material")}
    read = await read_outlines(p, wanted, kept, outlines)
    stamp = now()
    before = set(kept)
    with con:
        con.execute("DELETE FROM study_material")
        con.executemany(
            "INSERT INTO study_material (doc_id, course, exam_id, role, source, title, label, doc_type, ai, pages,"
            " versions, sections_json, added, modified, synced_at, outline_json, outline_at) VALUES (:doc_id, :course,"
            " :exam_id, :role, :source, :title, :label, :doc_type, :ai, :pages, :versions, :sections_json, :added,"
            " :modified, :at, :outline_json, :outline_at)",
            [{**r, "at": stamp} for r in wanted.values()])
    summary = {"materials": len(wanted), "added": len(set(wanted) - before), "dropped": len(before - set(wanted)),
               "outlines": read}
    log.info("study_materials_synced", **summary)
    return summary


# ---------- reading the index ----------

def rows(con: sqlite3.Connection, course: str | None = None) -> list[dict[str, Any]]:
    q, args = "SELECT * FROM study_material", ()
    if course:
        q, args = q + " WHERE course = ?", (course,)
    out: list[dict[str, Any]] = []
    for r in con.execute(q + " ORDER BY COALESCE(modified, added) DESC, doc_id DESC", args):
        m = dict(r)
        m["sections"] = json.loads(m.pop("sections_json") or "[]")
        m["outline"] = json.loads(m.pop("outline_json", None) or "[]")
        out.append(m)
    return out


def item(row: dict[str, Any], p: Any, exam_titles: dict[int, str]) -> dict[str, Any]:
    """A row as a page or a chat uses it: the PDF (Paperless's preview, newest version) and its Paperless page."""
    preview = str(p.preview(int(row["doc_id"])))
    sections = cast(list[dict[str, Any]], row.get("sections") or [])
    toc = cast(list[dict[str, Any]], row.get("outline") or [])

    def at(page: Any) -> str:
        return f"{preview}#page={page}" if page else preview

    return {"doc": row["doc_id"], "label": row["label"], "title": row["title"], "role": row["role"],
            "exam_id": row["exam_id"], "exam": exam_titles.get(int(row["exam_id"])) if row["exam_id"] else None,
            "url": preview, "details": str(p.link(int(row["doc_id"]))), "pages": row["pages"],
            "versions": row["versions"], "modified": row["modified"], "ai": bool(row["ai"]),
            "sections": [{**s, "url": at(s.get("page"))} for s in sections],
            "outline": [{**e, "url": at(e["page"])} for e in toc],
            "jump": [{**j, "url": at(j.get("page"))} for j in jumps(sections, toc)]}


def pick_sheet(items: list[dict[str, Any]], exam_id: int | None, own: bool,
               exam_rank: dict[int, int] | None = None) -> dict[str, Any] | None:
    """The sheet for that exam: its formula sheet; else (a course that allows his own) his cheat sheet; else the
    formula sheet of the course's latest exam (`exam_rank`: exam id → its order by date), marked so; else the newest
    filed. `items` are newest first."""
    for role in ("formula-sheet", *(("cheat-sheet",) if own else ())):
        hit = next((i for i in items if i["role"] == role and exam_id is not None and i["exam_id"] == exam_id), None)
        if hit:
            return {**hit, "why": "provided in the room" if role == "formula-sheet" else "your sheet"}
    if own:
        undated = next((i for i in items if i["role"] == "cheat-sheet" and i["exam_id"] is None), None)
        if undated:
            return {**undated, "why": "your sheet"}
    rank = exam_rank or {}
    others = [i for i in items if i["role"] == "formula-sheet"]
    other = max(others, key=lambda i: rank.get(i["exam_id"], -1), default=None)   # max keeps the first of ties
    if other:
        return {**other, "why": f"{other['exam']}'s sheet (none filed for this exam yet)" if other["exam"]
                else "the course's sheet"}
    return None


def pick_cram(items: list[dict[str, Any]], exam_id: int | None) -> dict[str, Any] | None:
    return next((i for i in items if i["role"] == "cram-sheet" and exam_id is not None and i["exam_id"] == exam_id),
                None)


def for_course(con: sqlite3.Connection, p: Any, course: str, exam_id: int | None, own: bool,
               exam_titles: dict[int, str]) -> dict[str, Any]:
    """A course's materials for one exam: the sheet and cram buttons, this exam's materials by role, and the rest
    (other exams', graded work) apart."""
    items = [item(r, p, exam_titles) for r in rows(con, course)]
    mine = [i for i in items if exam_id is not None and i["exam_id"] == exam_id]
    rest = [i for i in items if i not in mine]
    groups = [{"role": r, "name": ROLE_NAMES[r], "items": [i for i in mine if i["role"] == r]} for r in ORDER]
    earlier = [{"role": r, "name": ROLE_NAMES[r], "items": [i for i in rest if i["role"] == r]} for r in ORDER]
    rank = {e.id: n for n, e in enumerate(exams_by_course(con).get(course, []))}
    return {"exam_id": exam_id, "sheet": pick_sheet(items, exam_id, own, rank), "cram": pick_cram(items, exam_id),
            "groups": [g for g in groups if g["items"]], "earlier": [g for g in earlier if g["items"]]}


def linked_docs(text: str) -> list[tuple[int, int | None]]:
    """Paperless documents a calendar block's description links to: (document, page)."""
    return [(int(m[1]), int(m[2]) if m[2] else None) for m in DOC_LINK.finditer(text or "")]


def identity(title: str) -> str:
    """Two filings are the same material when their titles match, ignoring case, spacing, and punctuation."""
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def find_same(con: sqlite3.Connection, course: str, role: str, exam_id: int | None, title: str) -> int | None:
    """The document a new file should become a version of: same course, role, exam, and title."""
    for r in con.execute("SELECT doc_id, title, exam_id FROM study_material WHERE course = ? AND role = ?"
                         " ORDER BY COALESCE(modified, added) DESC", (course, role)):
        if r["exam_id"] == exam_id and identity(str(r["title"])) == identity(title):
            return int(r["doc_id"])
    return None


# ---------- filing (POST /study/materials; scripts/study_file.py) ----------

class FilingError(ValueError):
    pass


async def wait(task: Callable[[str], Awaitable[tuple[str, int | None, str]]], task_id: str,
               wait_s: float = 3, tries: int = 100) -> tuple[str, int | None, str]:
    import asyncio

    status, new_id, error = "pending", None, ""
    for _ in range(tries):
        status, new_id, error = await task(task_id)
        if status in ("success", "failure"):
            break
        await asyncio.sleep(wait_s)
    return status, new_id, error


def course_tag_name(courses_yaml: dict[str, Any], course: str) -> str:
    for c in cast(list[dict[str, Any]], courses_yaml.get("courses") or []):
        if str(c["code"]) == course:
            return str(c.get("paperless_tag") or f"{course[:4]}-{course[4:]}")
    return f"{course[:4]}-{course[4:]}"


async def mark(p: Any, doc_id: int, role: str | None, exam: str | None) -> None:
    """Set a document's Study role and/or Exam (an empty exam clears it)."""
    if role is not None and role not in ROLES:
        raise FilingError(f"role must be one of {', '.join(ROLES)}")
    fields = await fields_of(p)
    values: dict[int, Any] = {}
    if role is not None:
        values[int(fields[STUDY_FIELD]["id"])] = option_id(fields[STUDY_FIELD], role)
    if exam is not None:
        values[int(fields[EXAM_FIELD]["id"])] = exam.strip() or None
    if values:
        await p.set_custom_fields(doc_id, values)


def newest_checksum(doc: dict[str, Any]) -> str | None:
    """The sha256 of a document's newest version (Paperless 3 lists `versions` with their checksums)."""
    versions = cast(list[dict[str, Any]], doc.get("versions") or [])
    if not versions:
        return None
    return cast(str | None, max(versions, key=lambda v: str(v.get("added") or "")).get("checksum"))


async def file(p: Any, con: sqlite3.Connection, courses_yaml: dict[str, Any], pdf: bytes, filename: str, *,
               course: str, role: str, title: str, exam: str | None = None, ai: bool = False,
               doc_id: int | None = None, new: bool = False, label: str | None = None,
               semester: str | None = None) -> dict[str, Any]:
    """File a study material, or add it as a new version of the one it updates: `doc_id` when given, else the
    material with the same course, role, exam, and title (`new` forces a separate document). A new document is a
    Reference (never carded) with the course, semester, coursework, and TAMU tags (ai-generated and correspondent
    Claude when Claude wrote it), and its Study and Exam fields. `semester` names the semester tag ('Spring-26') for
    an earlier course's material; this semester's otherwise. The same file sent again changes nothing."""
    course = course.replace(" ", "").upper()
    if role not in ROLES:
        raise FilingError(f"role must be one of {', '.join(ROLES)}")
    if not re.fullmatch(r"[A-Z]{4}\d{3}", course):
        raise FilingError(f"course must look like PHYS207, not {course!r}")
    exam_row = match_exam(exams_by_course(con).get(course, []), exam_hint(exam or title), now()) if (exam or title) else None
    target = doc_id if doc_id is not None else (None if new else find_same(con, course, role,
                                                                             exam_row.id if exam_row else None, title))
    if target is not None:
        if newest_checksum(await p.raw_document(target)) == hashlib.sha256(pdf).hexdigest():
            return {"document": target, "version": False, "unchanged": True}   # Paperless takes a repeat as a version
        task = await p.new_version(target, pdf, filename, label)
        status, _, error = await wait(p.task, task)
        if status == "failure" and "duplicate" in error.lower():
            return {"document": target, "version": False, "unchanged": True}
        if status != "success":
            raise FilingError(f"Paperless didn't take the new version ({status}): {error[:300]}")
        if doc_id is not None and exam is not None:      # a version keeps its role; an exam given is set
            await mark(p, target, None, exam)
        log.info("study_material_version", doc=target, course=course, role=role)
        return {"document": target, "version": True, "unchanged": False}
    wanted = [t for t in [await p.tag_id(course_tag_name(courses_yaml, course), create=True),
                          await p.tag_id(semester or str(courses_yaml.get("paperless_semester_tag") or "")),
                          await p.tag_id("coursework"), await p.tag_id("TAMU"),
                          *([await p.tag_id(AI_TAG, create=True)] if ai else [])] if t is not None]
    doc_type = await p.document_type_id(FILED_TYPE, create=True)
    author = await p.correspondent_id("Claude", create=True) if ai else None
    task = await p.upload(pdf, filename, title, wanted, doc_type, correspondent=author)
    status, new_id, error = await wait(p.task, task)
    if status == "failure" and "duplicate" in error.lower():
        m = re.search(r"#(\d+)", error)
        return {"document": int(m[1]) if m else None, "version": False, "unchanged": True}
    if status != "success" or new_id is None:
        raise FilingError(f"Paperless didn't take the PDF ({status}): {error[:300]}")
    # Paperless's auto-matching adds tags and can retype (a sheet typed Exam would be read as a returned exam)
    await p.set_tags(new_id, sorted(set(wanted)), document_type=doc_type)
    await mark(p, new_id, role, exam or "")
    log.info("study_material_filed", doc=new_id, course=course, role=role, title=title)
    return {"document": new_id, "version": False, "unchanged": False}
