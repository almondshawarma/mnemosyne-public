"""Printed vs ink: a slide's printed text is the lecture, Aman's handwriting is his. On NUEN 201 L16 (2026-11-10) his
exploration on a blank page became four lecture cards; "don't take all of my own writing as what she said, it was
mostly just me stumbling around." His ink becomes questions or beyond-course cards, never lecture cards."""
import asyncio
import json
from pathlib import Path
from typing import Any

import pytest

from mnemosyne.cards import CardIn, Schema
from mnemosyne.generate.propose import check_question_card, generate, provenance, questions, user_content
from mnemosyne.pipeline import policy
from mnemosyne.verify import dedupe
from test_pipeline import TAG, ScriptedLLM, card, fenced, lecture

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / ".claude" / "skills" / "mnemosyne-cards" / "SKILL.md"
INK_TAGS = ["course::nuen201", "topic::nuclear::structure", "type::result", "src::notes"]


@pytest.fixture
def schema() -> Schema:
    return Schema.load(ROOT / "desktop" / "notetypes", ROOT / "config" / "decks.yaml")


def ink(front: str, **over: Any) -> dict[str, Any]:
    return card(front, **({"basis": "ink", "tags": INK_TAGS} | over))


def test_the_canon_says_print_is_the_lecture_and_ink_is_his() -> None:
    canon = SKILL.read_text(encoding="utf-8")
    assert "### Printed and ink" in canon
    for words in ("stumbling around", "never becomes a lecture card", "my own scribbling", "just me rooting around",
                  "no printed slide on it", '"basis": "ink"', "src::notes", "bare `course::<code>` tag"):
        assert words in canon, words


def test_the_lecture_prompt_tells_print_from_ink() -> None:
    header = user_content(lecture())[0]["text"]
    assert "his own writing is his, never the lecture's" in header and "basis" in header
    assert "strongest priority signals" not in header, "his ink was read as lecture content"
    partial = user_content(lecture(partial=True))[0]["text"]
    assert "printed content that's newly marked" in partial


def test_a_printed_card_needs_the_lecture_tag() -> None:
    assert provenance(CardIn.model_validate(card("printed", basis="printed")), TAG) == []
    assert provenance(CardIn.model_validate(card("unsaid")), TAG) == [], "no basis means printed"
    bare = CardIn.model_validate(card("bare", tags=INK_TAGS))
    assert provenance(bare, TAG) == [f"missing the lecture tag {TAG}"]


def test_an_ink_card_never_carries_the_lecture_tag() -> None:
    assert provenance(CardIn.model_validate(ink("p-hat")), TAG) == []
    as_lecture = CardIn.model_validate(card("p-hat", basis="ink"))   # the L16 mistake: lecture tag, src::slides
    found = provenance(as_lecture, TAG)
    assert any(f"can't carry {TAG}" in p for p in found)
    assert any("only src:: tag is src::notes" in p for p in found)
    mixed = CardIn.model_validate(ink("p-hat", tags=[*INK_TAGS, "src::slides"]))
    assert provenance(mixed, TAG) == ["basis is ink, so its only src:: tag is src::notes"]


def test_a_reading_s_ink_card_drops_the_book_tag_too() -> None:
    book = "src::book::griffiths::s1-2"
    assert provenance(CardIn.model_validate(ink("margin", tags=[*INK_TAGS, book])), book)
    assert provenance(CardIn.model_validate(ink("margin")), book) == []


def test_an_ink_card_with_the_lecture_tag_goes_back_for_the_retry(schema: Schema) -> None:
    stumbling = card("Operator that returns p from a plane wave", basis="ink")
    llm = ScriptedLLM(fenced([card("printed"), stumbling]),
                      fenced([card("printed", basis="printed"), ink("Operator that returns p from a plane wave")]))
    got = asyncio.run(generate(llm, "lecture", "CANON", "", lecture(), schema))
    assert got.payload is not None and got.problems == []
    by_front = {c.fields["Front"]: c for c in got.payload.cards}
    assert TAG in by_front["printed"].tags
    beyond = by_front["Operator that returns p from a plane wave"]
    assert beyond.basis == "ink" and TAG not in beyond.tags and "course::nuen201" in beyond.tags
    retry = llm.prompts[1][1][-1]["text"]
    assert "basis is ink" in retry and "can't carry" in retry


def test_an_unknown_basis_is_a_problem(schema: Schema) -> None:
    llm = ScriptedLLM(fenced([card("x", basis="handwritten")]), fenced([card("x", basis="handwritten")]))
    got = asyncio.run(generate(llm, "lecture", "CANON", "", lecture(), schema))
    assert got.payload is None and got.problems


def test_a_question_about_his_own_working_gets_an_ink_card(schema: Schema) -> None:
    heat = {"page": 4, "asked": "∂ₜψ = D∂ₓ²ψ → heat equation?", "about": "his own working", "kind": "connect",
            "answer": "Same form, but D → iħ/2m.", "sharper": "Why does the i turn decay into dispersion?",
            "beyond_course": True}
    printed_q = {"page": 2, "asked": "is this the norm?", "about": "normalization", "kind": "connect", "answer": "Yes."}
    doc = {"questions": [heat | {"card": ink("Free Schrödinger vs heat equation")},
                         heat | {"asked": "same, carded as lecture", "card": card("Schrödinger vs heat", basis="ink")},
                         printed_q | {"card": card("int |Psi|^2 dx as an inner product", basis="printed")}]}
    good, as_lecture, printed = questions(doc, schema, TAG)
    assert good["card_problems"] == [] and printed["card_problems"] == []
    assert any("can't carry" in p for p in as_lecture["card_problems"]), "kept, but with the problem named"


def test_a_question_card_written_later_follows_the_same_rule(schema: Schema) -> None:
    got, _, found = check_question_card({"card": card("Schrödinger vs heat", basis="ink")}, TAG, schema, None)
    assert got is None and any("can't carry" in p for p in found)
    got, _, found = check_question_card({"card": ink("Schrödinger vs heat")}, TAG, schema, None)
    assert found == [] and got is not None and got["basis"] == "ink" and TAG not in got["tags"]


def test_ink_cards_wait_for_aman() -> None:
    new = dedupe.Match("new", 0.1, None, "")
    approval = {"auto_approve": ["slides"]}
    assert policy(CardIn.model_validate(card("printed", basis="printed")), "slides", ("pass", ""), new, False,
                  approval).approved
    held = policy(CardIn.model_validate(ink("p-hat")), "slides", ("pass", ""), new, False, approval)
    assert not held.approved and held.reason is not None and "Aman's own writing" in held.reason


def test_the_payload_example_shows_basis() -> None:
    canon = SKILL.read_text(encoding="utf-8")
    block = canon.split("## Payload schema", 1)[1].split("```json", 1)[1].split("```", 1)[0]
    assert '"basis": "printed|ink"' in block
    json.loads(block.replace("printed|ink", "printed"))  # still the JSON shape the prompt shows
