"""A card's link opens its document's PDF at the card's page."""

import json
import sqlite3
from pathlib import Path

from mnemosyne import pagelink
from mnemosyne.ledger import store
from mnemosyne.ledger.db import connect, migrate

BASE = "http://<obelisk>:8000"


def test_the_page_source_names() -> None:
    assert pagelink.page_in("NUEN201 L07 slide 12") == 12
    assert pagelink.page_in("MATH309 L07 p4") == 4
    assert pagelink.page_in("MEEN 221 Exam 01, Q5, p. 2") == 2
    assert pagelink.page_in("Chen pp. 39-47") == 39
    assert pagelink.page_in("MATH309 L06 slides 4-5, Def 4.1.1") == 4
    for none in ("MATH309 L06 Def 4.1.1", "MEEN221 L27 Problem 7-26", "MATH309 L07 Prop 3", "PHYS 207 Exam I, Q5", ""):
        assert pagelink.page_in(none) is None, none


def test_links_become_the_preview_at_a_page() -> None:
    details = f"{BASE}/documents/488/details"
    assert pagelink.at_page(details, 4) == f"{BASE}/api/documents/488/preview/#page=4"
    assert pagelink.at_page(details, None) == f"{BASE}/api/documents/488/preview/"
    again = pagelink.at_page(pagelink.at_page(details, 4), 7)
    assert again == f"{BASE}/api/documents/488/preview/#page=7", "a preview link moves to another page, same host"
    assert pagelink.at_page("http://obelisk:8083/book/28", 3) == "http://obelisk:8083/book/28", "not Paperless"
    assert pagelink.moved(f"{BASE}/api/documents/48/preview/#page=4", 48, 501) == \
        f"{BASE}/api/documents/501/preview/#page=4"


TEXTS = {
    1: "MATH 309 Lecture 6\nLinear Transformations",
    2: "Definition 4.1.10 A one-to-one map ...",
    3: "Definition 4.1.1\nA mapping L from V to W is a linear transformation if L(av1 + bv2) = aL(v1) + bL(v2)",
    4: "Example 4.1.5 The norm map M(x) = sqrt(x1^2 + x2^2) is not linear",
    5: "Problem 7-26 Draw the shear and moment diagrams for the beam",
}


def test_a_label_finds_its_page_and_not_a_longer_number() -> None:
    assert pagelink.by_label("MATH309 L06 Def 4.1.1", TEXTS) == 3, "not Definition 4.1.10 on page 2"
    assert pagelink.by_label("MATH309 L06 Ex 4.1.5", TEXTS) == 4
    assert pagelink.by_label("MEEN221 L27 Problem 7-26", TEXTS) == 5
    assert pagelink.by_label("MATH309 L06 Thm 4.9", TEXTS) is None


def test_words_find_a_page_only_when_one_clearly_leads() -> None:
    fields = {"Front": "Draw the shear and moment diagrams: what does the beam's moment do?", "Back": "...",
              "Source": "MEEN221 L27 shear-and-moment problem"}
    assert pagelink.locate(fields["Source"], pagelink.card_text(fields), TEXTS) == 5
    assert pagelink.by_words("linear", TEXTS) is None, "too little to go on"


def test_relink_keeps_each_cards_page(tmp_path: Path) -> None:
    con: sqlite3.Connection = connect(tmp_path / "l.db")
    migrate(con)
    con.execute("INSERT INTO card_source (payload_hash, origin, kind, link, received_at) VALUES ('h', 'paperless',"
                " 'slides', ?, 'now')", (f"{BASE}/documents/48/details",))
    con.execute("INSERT INTO card_batch (id, source_id, status, created_at) VALUES ('b', 1, 'pending', 'now')")
    for i, (link, note) in enumerate([(f"{BASE}/api/documents/48/preview/#page=4", 11),
                                      (f"{BASE}/documents/48/details", None),
                                      (f"{BASE}/api/documents/480/preview/#page=2", 12)]):
        con.execute("INSERT INTO card_draft (mnemosyne_id, batch_id, content_hash, note_type, deck, fields_json,"
                    " tags_json, mode, status, note_id, created_at, updated_at) VALUES (?, 'b', ?, 'M-Basic', 'Now',"
                    " ?, '[]', 'audio', ?, ?, 'now', 'now')",
                    (f"m{i}", f"c{i}", json.dumps({"SourceLink": link}), "written" if note else "pending", note))
    assert store.relink(con, 48, 501) == [(11, f"{BASE}/api/documents/501/preview/#page=4")]
    links = [json.loads(r[0])["SourceLink"] for r in con.execute("SELECT fields_json FROM card_draft ORDER BY id")]
    assert links == [f"{BASE}/api/documents/501/preview/#page=4", f"{BASE}/documents/501/details",
                     f"{BASE}/api/documents/480/preview/#page=2"], "document 480 isn't 48"
    assert con.execute("SELECT link FROM card_source").fetchone()[0] == f"{BASE}/documents/501/details"


def test_a_book_link_opens_calibre_web_at_the_pdf_page() -> None:
    assert pagelink.book("http://<obelisk>:8083/", 25, 180) == "http://<obelisk>:8083/read/25/pdf#page=180"
    assert pagelink.book("http://h:8083", 25, None) == "http://h:8083/read/25/pdf"
    assert pagelink.at_page("http://h:8083/read/25/pdf#page=180", 3) == "http://h:8083/read/25/pdf#page=180"
