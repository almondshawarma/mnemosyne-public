"""scripts/calibre_org.py: his Calibre library organized from config/calibre.yaml (docs/design/calibre-organization.md)."""
import importlib.util
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("calibre_org", ROOT / "scripts" / "calibre_org.py")
assert spec and spec.loader
org: Any = importlib.util.module_from_spec(spec)
spec.loader.exec_module(org)


def config() -> dict[str, Any]:
    cfg = yaml.safe_load((ROOT / "config" / "calibre.yaml").read_text(encoding="utf-8"))
    cfg["books"] = {int(k): v for k, v in cfg["books"].items()}
    return cfg


def topics() -> set[str]:
    return org.topic_names(yaml.safe_load((ROOT / "config" / "topics.yaml").read_text(encoding="utf-8")))


def test_the_config_names_only_known_kinds_and_topics() -> None:
    assert org.check(config(), topics()) == []


def test_every_study_book_has_a_subject_and_every_book_one_kind() -> None:
    """A1, A2."""
    for cid, e in config()["books"].items():
        assert isinstance(e["kind"], str), cid
        if e["kind"] not in ("cookbook", "manual"):
            assert e.get("subjects"), f"book {cid} has no subject"


def test_every_books_yaml_book_is_classified() -> None:
    catalog = yaml.safe_load((ROOT / "config" / "books.yaml").read_text(encoding="utf-8"))
    ids = {int(b["calibre"]) for b in catalog["books"].values() if b.get("calibre") is not None}
    assert ids <= set(config()["books"])


def test_course_tags_come_from_books_yaml() -> None:
    """A3: a map of courses (Young: PHYS207, PHYS221) gives each."""
    catalog = yaml.safe_load((ROOT / "config" / "books.yaml").read_text(encoding="utf-8"))
    courses = org.courses_by_book(catalog)
    assert courses[34] == ["PHYS207", "PHYS221"]
    assert courses[24] == ["MATH309"]
    assert 28 not in courses


def test_a_branch_brings_its_domain() -> None:
    tags = org.owned_tags({"kind": "textbook", "subjects": ["physics.em", "math.calculus"]}, ["PHYS207"])
    assert tags == ["course:PHYS207", "kind:textbook", "subject:math", "subject:math.calculus", "subject:physics",
                    "subject:physics.em"]


def test_his_tags_and_the_ai_tags_stay_the_junk_and_stale_families_go() -> None:
    """A5."""
    current = ["ai:text-clean", "mnemosyne:chen", "Landau Damping", "to-read", "subject:physics", "kind:reference"]
    out = org.new_tags(current, {"kind": "textbook", "subjects": ["plasma"]}, [], {"Landau Damping"})
    assert out == ["ai:text-clean", "kind:textbook", "mnemosyne:chen", "subject:plasma", "to-read"]


def test_an_unclassified_book_keeps_its_tags_but_loses_the_dropped_ones() -> None:
    assert org.new_tags(["kind:textbook", "Science", "x"], None, [], {"Science"}) == ["kind:textbook", "x"]


def test_a_second_run_is_a_no_op() -> None:
    """A7."""
    entry = {"kind": "problems", "subjects": ["math.calculus"], "series": "Schaum's Outlines", "series_index": 3,
             "author_sort": "Spiegel, Murray R.", "identifiers": {"archive": "x"}}
    book: dict[str, Any] = {"tags": ["ai:text-clean", "Science"], "series": None, "series_index": 1.0,
                            "author_sort": "Lipschutz", "identifiers": {"isbn": "1"}}
    ch = org.plan_book(book, entry, [], {"Science"})
    assert ch["identifiers"] == {"isbn": "1", "archive": "x"} and ch["series_index"] == 3.0
    assert org.plan_book({**book, **ch}, entry, [], {"Science"}) == {}


def test_shelves_only_gain_books() -> None:
    """A4: a book he shelved by hand stays; a new shelf is planned with its books."""
    shelves = [{"name": "Textbooks", "any": ["kind:textbook"]}, {"name": "Problem books", "any": ["kind:problems"]}]
    after = {1: ["kind:textbook"], 2: ["kind:problems"], 3: ["kind:method"]}
    add = org.plan_shelves(shelves, after, {"Textbooks": {1, 3}})
    assert add == {"Problem books": [2]}
