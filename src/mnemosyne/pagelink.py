"""A card's SourceLink opens its Paperless document at the card's page: the PDF itself (Paperless's preview, which a
phone's browser shows directly), not the details page and its menus. The page comes from the card's Source ("NUEN201
L07 slide 12", "MATH309 L06 p4, Def 4.1.1"); when Source names only a label ("Def 4.1.1", "Problem 7-26"), the page is
found where the document's text has that label, and failing that, where it has the card's own words."""

import math
import re
import unicodedata
from collections import Counter
from collections.abc import Mapping

DOC = re.compile(r"/documents/(\d+)/")
PAGE = re.compile(r"(?<![A-Za-z])(?:slides?|pages?|pp?)\.?\s*(\d{1,4})\b", re.IGNORECASE)

# A label in Source, and the words a document may print it with
LABEL = re.compile(r"\b(Definition|Def|Example|Ex|Theorem|Thm|Remark|Rem|Lemma|Corollary|Cor|Proposition|Prop|"
                   r"Figure|Fig|Table|Problem|Prob|Question|Exercise|Section|Sec)\.?\s*(\d+(?:[.\-]\d+)*[a-z]?)\b",
                   re.IGNORECASE)
NAMES = {"def": "definition", "ex": "example", "thm": "theorem", "rem": "remark", "cor": "corollary",
         "prop": "proposition", "fig": "figure", "prob": "problem", "sec": "section"}
SHORT = {v: k for k, v in NAMES.items()}

WORD = re.compile(r"[a-z][a-z]{3,}")
TEX = re.compile(r"\\[a-zA-Z]+|<[^>]+>|\{\{c\d+::|::[^}]*\}\}|&\w+;")
STOP = frozenset(["this", "that", "with", "from", "have", "what", "when", "where", "which", "there", "their", "them", "they", "then", "than", "these", "those", "into", "about", "does", "will", "would", "could", "should", "while", "being", "been", "were", "your", "more", "most", "some", "such", "only", "also", "each", "other", "over", "under", "between", "because", "after", "before", "same", "very", "much", "many", "just", "like", "make", "made", "using", "used", "find", "given", "show", "shown", "value", "values", "equal", "equals", "answer", "question", "true", "false"])


def doc_of(link: str) -> int | None:
    found = DOC.search(link or "")
    return int(found.group(1)) if found else None


def preview(public_url: str, doc_id: int, page: int | None) -> str:
    """The document's PDF in the browser, at `page` when there is one."""
    return f"{public_url.rstrip('/')}/api/documents/{doc_id}/preview/" + (f"#page={page}" if page else "")


def book(public_url: str, calibre_id: int, pdf_page: int | None) -> str:
    """A Calibre book in Calibre-Web's reader, at `pdf_page` (a PDF page, never a printed one). The reader honors
    #page on every device (Aman, 2026-11-15)."""
    return f"{public_url.rstrip('/')}/read/{calibre_id}/pdf" + (f"#page={pdf_page}" if pdf_page else "")


def at_page(link: str, page: int | None) -> str:
    """A Paperless link (details page or preview, any page) as the preview at `page`, on the same host. Anything
    else (a Calibre book, a video) comes back as it was."""
    found = DOC.search(link or "")
    if found is None:
        return link
    base = link[:found.start()].removesuffix("/api")
    return preview(base, int(found.group(1)), page)


def moved(link: str, old: int, new: int) -> str:
    """A card's link after its document was replaced by a new copy: same form, same page, the new id."""
    return link.replace(f"/documents/{old}/", f"/documents/{new}/", 1)


def doc_pattern(doc_id: int) -> str:
    """SQL LIKE for any link to the document, whatever its form or page."""
    return f"%/documents/{doc_id}/%"


def page_in(source: str) -> int | None:
    """The page Source names: "slide 12", "p4", "p. 4", "page 4", "pp. 3-5" (the first)."""
    found = PAGE.search(source or "")
    return int(found.group(1)) if found else None


def _label_pattern(word: str, number: str) -> re.Pattern[str]:
    word = word.lower()
    full = NAMES.get(word, word)
    words = {full, SHORT.get(full, full)}
    alt = "|".join(sorted((re.escape(w) for w in words), key=len, reverse=True))
    # "Definition 4.1.1" but never "Definition 4.1.10"; numbers may wrap onto the next line in a PDF's text
    return re.compile(rf"\b(?:{alt})\.?\s*{re.escape(number)}(?!\.?\d)", re.IGNORECASE)


def plain(text: str) -> str:
    """A PDF's text as typed: ligatures apart ("Deﬁnition" → "Definition"), full-width forms folded."""
    return unicodedata.normalize("NFKC", text)


def by_label(source: str, texts: Mapping[int, str], sections: bool = False) -> int | None:
    """The first page that prints a label Source cites ("Def 4.1.1" → "Definition 4.1.1"). A section's label only
    with `sections`: it finds where the section starts, which is a weaker guess than the card's own words."""
    for m in LABEL.finditer(source or ""):
        if (m.group(1).lower() in ("section", "sec")) != sections:
            continue
        pattern = _label_pattern(m.group(1), m.group(2))
        for number in sorted(texts):
            if pattern.search(plain(texts[number])):
                return number
    return None


def _words(text: str) -> set[str]:
    return {w for w in WORD.findall(TEX.sub(" ", plain(text)).lower()) if w not in STOP}


def by_words(card_text: str, texts: Mapping[int, str], floor: float = 4.0, lead: float = 1.5) -> int | None:
    """The page that shares the most telling words with the card, when one clearly leads: rare words count more
    (idf over the document's pages). None when no page is a clear match, so a card never points at a guess."""
    want = _words(card_text)
    pages = {n: _words(t) for n, t in texts.items()}
    if not want or not pages:
        return None
    df = Counter(w for ws in pages.values() for w in ws & want)
    idf = {w: math.log((1 + len(pages)) / (1 + d)) for w, d in df.items()}
    scores = sorted(((sum(idf[w] for w in ws & want), n) for n, ws in pages.items()), reverse=True)
    best, page = scores[0]
    runner = scores[1][0] if len(scores) > 1 else 0.0
    return page if best >= floor and best >= lead * runner else None


def find(source: str, card_text: str, texts: Mapping[int, str]) -> tuple[int | None, str]:
    """The card's page and how it was found: as Source names it, else by the label it cites (a definition, example,
    theorem, problem, figure), else by its words, else where the section it cites starts."""
    if (page := page_in(source)) is not None:
        return page, "source"
    if (page := by_label(source, texts)) is not None:
        return page, "label"
    if (page := by_words(card_text, texts)) is not None:
        return page, "words"
    if (page := by_label(source, texts, sections=True)) is not None:
        return page, "section"
    return None, "none"


def locate(source: str, card_text: str, texts: Mapping[int, str]) -> int | None:
    return find(source, card_text, texts)[0]


def card_text(fields: Mapping[str, str]) -> str:
    """The words a card is about: its content fields, not Source, links, ids, or speech."""
    skip = re.compile(r"^(Source|SourceLink|MnemosyneID|Speak|Audio|Reverse|Produce|Read|Lang|IPA)")
    return " ".join(str(v) for k, v in fields.items() if not skip.match(k))
