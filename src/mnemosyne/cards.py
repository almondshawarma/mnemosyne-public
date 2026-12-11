"""The card payload from SKILL.md: schema, structural checks, and how a draft becomes an Anki note.

Content rules (what makes a good card) live in SKILL.md. This module only checks form.
"""

import hashlib
import json
import os
import re
import time
import uuid
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PIPELINE_OWNED = frozenset({"MnemosyneID", "AudioFront", "AudioBack", "TargetAudio", "SoundAudio",
                            "ExampleAudio", "PromptAudio", "Video"})
SPEECH: dict[str, tuple[str, ...]] = {
    "M-Basic": ("SpeakFront", "SpeakBack"), "M-Estimate": ("SpeakQuestion", "SpeakAnswer"),
    "M-Error": ("SpeakSituation", "SpeakFix"), "M-Cloze": ("SpeakText",), "M-Lang": ("SpeakMeaning",),
}
OCCLUSION = "M-Occlusion"
FIGURE_FIELDS = ("Image", "Occlusion")   # filled by the pipeline from the card's `figure` (figures.py)
TAG = re.compile(r"^(course|topic|principle|convention|type|src|lang|ipa)(::[a-z0-9]+(-[a-z0-9]+)*)+$")


MATH_SPAN = re.compile(r"\\\(.*?\\\)|\\\[.*?\\\]", re.DOTALL)


def safe_math(value: str) -> str:
    """Write < and > inside \\( \\) and \\[ \\] as \\lt and \\gt. A field is HTML, so Anki's editor reads a raw `<`
    followed by a letter (\\(r<r_0\\)) as the start of a tag: opening the note once turns the rest of the field into
    stray markup (three PHYS 207 prompts, 2026-11). MathJax draws \\lt and \\gt the same, and they hold no `<`."""
    def fix(m: re.Match[str]) -> str:
        s = m.group().replace("\\left<", "\\left\\langle ").replace("\\right>", "\\right\\rangle ")
        return s.replace("<", "\\lt ").replace(">", "\\gt ")
    return MATH_SPAN.sub(fix, value)


class Source(BaseModel):
    model_config = ConfigDict(extra="ignore")
    kind: str = Field(min_length=1, max_length=40)
    course: str | None = None
    lecture: int | None = None
    ref: str | None = None
    link: str | None = None


class Check(BaseModel):
    model_config = ConfigDict(extra="ignore")
    quantity: str
    value: str
    tolerance: str


UPLOAD = re.compile(r"mn_fig_[0-9a-f]{20}\.(png|jpg)")   # a figure file: a slide's crop, or a photo (POST /figures)


class Region(BaseModel):
    """One part of an uploaded photo (docs/figures-plan.md, "Photos"): its name, and its box as fractions of the
    image. The pipeline prints the name as a tag on the part and hides the tag, as a slide's label is hidden."""
    model_config = ConfigDict(extra="ignore")
    label: str = Field(min_length=1, max_length=60)
    box: list[float] = Field(min_length=4, max_length=4)
    # Where the tag (and so the mask) goes, as fractions of the image: over the part's own printed name plate, so
    # the card can't be read off the panel. Default: the part's top-left corner.
    tag: list[float] | None = Field(default=None, min_length=4, max_length=4)


class FigureSpec(BaseModel):
    """What an M-Occlusion card hides (docs/figures-plan.md). Either labels on one slide, by their printed text,
    which the pipeline finds (the model never gives coordinates there); or, on a photo Aman took or a freely licensed
    one, named regions with boxes, since a photo has no printed labels. Either way the pipeline fills Image and
    Occlusion."""
    model_config = ConfigDict(extra="ignore")
    page: int | None = Field(default=None, ge=1)
    hide: list[str] = Field(default_factory=list[str], max_length=6)
    crop: list[float] | None = None   # [x0, y0, x1, y1] as fractions of the page, when the slide has two figures
    image: str | None = None          # an uploaded photo's file (POST /figures), instead of a slide
    regions: list[Region] = Field(default_factory=list[Region], max_length=12)   # up to 6 names; a name may repeat

    @model_validator(mode="after")
    def six_names(self) -> "FigureSpec":
        if len({r.label for r in self.regions}) > 6:
            raise ValueError("at most 6 names on one photo (canon 24); a repeated part shares its name")
        return self

    @model_validator(mode="after")
    def one_kind(self) -> "FigureSpec":
        if self.image is None:
            if self.page is None or not self.hide:
                raise ValueError("a slide figure needs `page` and `hide`")
            if self.regions:
                raise ValueError("`regions` go with an uploaded `image`, not a slide")
        else:
            if not UPLOAD.fullmatch(self.image):
                raise ValueError("`image` must be an uploaded figure file (mn_fig_<sha>.jpg)")
            if not self.regions or self.page is not None or self.hide:
                raise ValueError("a photo figure takes `image` and `regions`, not `page` or `hide`")
            for r in self.regions:
                for name, b in (("box", r.box), ("tag", r.tag)):
                    if b is not None and not (0 <= b[0] < b[2] <= 1 and 0 <= b[1] < b[3] <= 1):
                        raise ValueError(f"region {r.label!r}: {name} must be [x0, y0, x1, y1] fractions, "
                                         "x0 < x1, y0 < y1")
        return self


class CardIn(BaseModel):
    """One card as the skill emits it. Review-only keys (golden, why, question, key) are ignored."""

    model_config = ConfigDict(extra="ignore")
    note_type: str
    deck: str
    fields: dict[str, str]
    tags: list[str] = Field(default_factory=list[str])
    mode: Literal["audio", "visual"]
    checks: list[Check] = Field(default_factory=list[Check])
    confidence: float | None = None
    question: str | None = None   # something only Aman can answer; the card waits for his review
    figure: FigureSpec | None = None   # M-Occlusion only, until the pipeline resolves it
    image: str | None = None           # M-Basic only: an uploaded photo shown under the Front (a visual ID card)
    # Where a card from a page comes from: what the page prints, or Aman's own handwriting on it. An ink card is never
    # the lecture's (canon, "Printed and ink"): no lecture tag, and it waits for his review. Missing means printed.
    basis: Literal["printed", "ink"] | None = None

    @field_validator("fields")
    @classmethod
    def _safe_math(cls, fields: dict[str, str]) -> dict[str, str]:
        return {k: safe_math(v) for k, v in fields.items()}


class Payload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    source: Source
    cards: list[CardIn] = Field(min_length=1, max_length=200)


def vocabulary(topics_yaml: Path) -> frozenset[str]:
    """Every topic::, principle:: and convention:: tag config/topics.yaml allows (canon 22): each path through
    `domains`, at any depth, each of `principles`, and each member of a `conventions` group (convention::work::by-system;
    the group alone names no convention, so it isn't a tag)."""
    topics: dict[str, object] = yaml.safe_load(topics_yaml.read_text(encoding="utf-8")) or {}

    def walk(node: object, prefix: str) -> list[str]:
        out: list[str] = []
        if isinstance(node, dict):
            items: dict[object, object] = node  # pyright: ignore[reportUnknownVariableType]
            for key, child in items.items():
                out += [f"{prefix}::{key}", *walk(child, f"{prefix}::{key}")]
        elif isinstance(node, list):
            leaves: list[object] = node  # pyright: ignore[reportUnknownVariableType]
            out += [f"{prefix}::{leaf}" for leaf in leaves]
        return out

    principles: object = topics.get("principles") or []
    named = walk(principles, "principle")
    conventions = [t for t in walk(topics.get("conventions") or {}, "convention") if t.count("::") == 2]
    return frozenset(walk(topics.get("domains") or {}, "topic") + named + conventions)


class Schema:
    """Note types and decks the collection actually has, loaded from the repo, and the tag vocabulary when given."""

    def __init__(self, notetypes: dict[str, list[str]], decks: set[str], vocab: frozenset[str] | None = None) -> None:
        self.notetypes = notetypes
        self.decks = decks
        self.vocab = vocab

    @classmethod
    def load(cls, notetypes_dir: Path, decks_yaml: Path, topics_yaml: Path | None = None) -> "Schema":
        notetypes: dict[str, list[str]] = {}
        for path in sorted(notetypes_dir.glob("M-*.json")):
            spec = json.loads(path.read_text(encoding="utf-8"))
            notetypes[str(spec["name"])] = [str(f) for f in spec["fields"]]
        decks = yaml.safe_load(decks_yaml.read_text(encoding="utf-8"))["decks"]
        return cls(notetypes, {str(d) for d in decks}, vocabulary(topics_yaml) if topics_yaml else None)

    def tag_problems(self, card: CardIn) -> list[str]:
        """topic::, principle:: and convention:: tags that config/topics.yaml doesn't have. Kept apart from problems():
        legacy notes keep their tags (leech rewrites), and a lecture's generated card is held with this reason, not
        dropped."""
        if self.vocab is None:
            return []
        unknown = [t for t in card.tags if t.startswith(("topic::", "principle::", "convention::")) and t not in self.vocab]
        return [f"not in config/topics.yaml (add it there, or use a tag that is): {', '.join(unknown)}"] if unknown else []

    def problems(self, card: CardIn) -> list[str]:
        """Everything structurally wrong with a card; empty means it can become a note."""
        out: list[str] = []
        fields = self.notetypes.get(card.note_type)
        if fields is None:
            return [f"unknown note type {card.note_type}"]
        allowed = set(fields) - PIPELINE_OWNED
        if extra := set(card.fields) - allowed:
            out.append(f"unknown or pipeline-owned fields: {', '.join(sorted(extra))}")
        # The first field a card supplies itself (M-Sign's first, Video, is the pipeline's) can't be empty
        lead = next(f for f in fields if f not in PIPELINE_OWNED and not (card.note_type == OCCLUSION and
                                                                          f in FIGURE_FIELDS))
        if not card.fields.get(lead, "").strip():
            out.append(f"{lead} is empty")
        if card.deck not in self.decks:
            out.append(f"unknown deck {card.deck}")
        for name in SPEECH.get(card.note_type, ()):
            if bool(card.fields.get(name, "").strip()) != (card.mode == "audio"):
                out.append(f"{name} must be filled exactly when mode is audio")
            if "\\" in card.fields.get(name, ""):
                out.append(f"{name} must be plain speech, not TeX")
        for name, value in card.fields.items():
            if "$" in value:
                out.append(f"{name}: use \\( \\) for math, never $")
            if value.count("\\(") != value.count("\\)"):
                out.append(f"{name}: unbalanced \\( \\)")
        if bad := [t for t in card.tags if not TAG.match(t)]:
            out.append(f"bad tags: {', '.join(bad)}")
        if sum(t.startswith("type::") for t in card.tags) != 1:
            out.append("needs exactly one type:: tag")
        if card.note_type == OCCLUSION:
            resolved = all(card.fields.get(f, "").strip() for f in FIGURE_FIELDS)
            if card.figure is None and not resolved:
                out.append("an M-Occlusion card needs a `figure` (page and labels to hide)")
            if card.figure is not None and any(card.fields.get(f, "").strip() for f in FIGURE_FIELDS):
                out.append("the pipeline fills Image and Occlusion from the `figure`; leave them out")
            if resolved and not re.fullmatch(r'<img src="mn_fig_[0-9a-f]+\.(png|jpg)">', card.fields["Image"].strip()):
                out.append("Image must be a figure the pipeline cropped")
            if card.mode != "visual":
                out.append("an M-Occlusion card is mode visual")
        elif card.figure is not None:
            out.append("only M-Occlusion cards take a `figure`")
        if card.image is not None:
            if card.note_type != "M-Basic":
                out.append("only M-Basic cards take an `image`")
            if not UPLOAD.fullmatch(card.image):
                out.append("`image` must be an uploaded figure file (mn_fig_<sha>.jpg)")
            if card.mode != "visual":
                out.append("a card with an `image` is mode visual")
        if card.note_type == "M-Basic" and "<img" in card.fields.get("Front", "") and card.mode != "visual":
            out.append("a card with a picture on its Front is mode visual")
        return out

    def note_fields(self, card: CardIn, mnemosyne_id: str) -> dict[str, str]:
        """Every field of the note type, with the card's values and its MnemosyneID."""
        return {name: card.fields.get(name, "") for name in self.notetypes[card.note_type]} | {
            "MnemosyneID": mnemosyne_id}


def note_tags(card: CardIn, probation: bool) -> list[str]:
    """The card's tags plus what the pipeline owns: gen::ai, mode::*, and status::probation."""
    extra = ["gen::ai", f"mode::{card.mode}"] + (["status::probation"] if probation else [])
    return list(dict.fromkeys([*card.tags, *extra]))


def content_hash(card: CardIn) -> str:
    """Identity of a card's content: same note type and fields means the same card."""
    body = json.dumps({"t": card.note_type, "f": {k: v.strip() for k, v in card.fields.items()}},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(body.encode()).hexdigest()


def payload_hash(payload: Payload) -> str:
    return hashlib.sha256(payload.model_dump_json().encode()).hexdigest()


def uuid7() -> str:
    """RFC 9562 UUIDv7: 48-bit ms timestamp, then random bits."""
    ms = time.time_ns() // 1_000_000
    rand = int.from_bytes(os.urandom(10))
    value = (ms << 80) | (0x7 << 76) | ((rand >> 64) & 0xFFF) << 64 | (0b10 << 62) | (rand & ((1 << 62) - 1))
    return str(uuid.UUID(int=value))
