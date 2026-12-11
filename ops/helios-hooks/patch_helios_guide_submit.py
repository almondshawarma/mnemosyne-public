"""Guide filing from a chat (2026-11-20, handoff "guide filing tools"): adds to every Helios MCP instance
- mnemosyne_guide_submit: a guide a claude.ai session wrote, held for Aman. The PDF travels by the synced inbox
  (laptop C:/Helios/Sources/.inbox -> the vault's Sources/.inbox on the Obelisk); the tool sends only the manifest and
  the file's name. Nothing is filed or built until he taps File on /review (invariant 7). The propose token is enough.
- mnemosyne_guides: the guides, or one guide's section decks (cards new / seen / held / weak, cards waiting for review).
- mnemosyne_topics: the topic:: and principle:: vocabulary (config/topics.yaml), so cards pick valid tags first time.
and says in mnemosyne_search_cards' description that each card now carries its note's tags.
Backs up to *.bak-mnemosyne-guide-submit and refuses to run twice."""
import shutil
import sys
from pathlib import Path

STACK = Path.home() / "helios" / "stack"
HOOKS = Path.home() / "helios" / "mnemosyne" / "ops" / "helios-hooks"
ANCHOR = "    if mnemo.can_approve():\n"
TOOLS = '''    @mcp.tool()
    def mnemosyne_guide_submit(manifest: dict, pdf: str, note: str = "") -> dict:
        """File a guide you wrote for Aman (the mnemosyne-guide skill) once he approves it. First write the PDF into
        his connected folder C:\\\\Helios\\\\Sources\\\\.inbox with device_commit_files (Syncthing carries it to the Obelisk
        in seconds), then call this with `pdf` = the file's name there ("why-light.pdf") and `manifest` = the guide's
        guide.yaml as a JSON object: slug (lowercase-hyphenated; the src::guide::<slug>::s<n> tag), title (Paperless
        files it as "Guide - <title>"), deck (Why-Light -> ~Guide::Why-Light), courses (["PHYS221", ...]),
        paperless_tags (existing subject tags: physics, math, nuclear, coursework, TAMU), active_days (21), and
        sections: [{n, name (the deck name: no colons or quotes), title, page (the PDF page it starts on), notes:
        [existing Anki note ids from mnemosyne_search_cards for that section]}]. Every note id must exist.
        Nothing is filed yet: the guide waits on Aman's /review page, and his File puts it in Paperless (type Guide)
        and builds the section decks. Propose its new cards separately with mnemosyne_propose_cards, each tagged
        src::guide::<slug>::s<n> with Source "<Deck> guide p. <page>, §<n> <heading>" and SourceLink "{doc}": filing
        links them to the guide at that page. Sending the same slug again replaces a proposal that's still waiting.
        If the file isn't there yet, wait a minute (sync) and retry."""
        return mnemo.guide_submit(manifest, pdf, note)

    @mcp.tool()
    def mnemosyne_guides(slug: str = "") -> dict:
        """Aman's guides (the mnemosyne-guide skill's documents and exam sets): each one's Paperless link, its decks,
        and the src::guide:: tag of each section. With `slug`, how that guide's section decks look: per section,
        the cards it can hold (new, seen, held at R >= 0.9, weak) and the cards proposed for it that still wait for
        his review. Read-only."""
        return mnemo.guides(slug)

    @mcp.tool()
    def mnemosyne_topics() -> dict:
        """Every topic:: and principle:: tag a card may carry (config/topics.yaml, canon 22), and the aliases that
        replace old paths. A card with a tag not listed here is refused, so pick tags from this before proposing
        cards. A card's FIRST topic:: tag is its home domain; use the deepest node that fits."""
        return mnemo.topics()

'''
SEARCH_OLD = '''        ("tag:course::nuen201::l07*", "prop:r<0.8"). Check this before explaining a topic or writing cards."""
'''
SEARCH_NEW = '''        ("tag:course::nuen201::l07*", "prop:r<0.8"). Each card carries its note's `tags` (course::, topic::,
        src::guide::<slug>::s<n>). Check this before explaining a topic or writing cards."""
'''


def main() -> None:
    srv = STACK / "mcp" / "server.py"
    text = srv.read_text()
    if "mnemosyne_guide_submit" in text:
        sys.exit("already patched")
    if text.count(ANCHOR) != 1:
        sys.exit(f"abort: anchor found {text.count(ANCHOR)} times")
    if text.count(SEARCH_OLD) != 1:
        sys.exit("abort: mnemosyne_search_cards' description isn't the one this patch expects")
    new = text.replace(ANCHOR, TOOLS + ANCHOR).replace(SEARCH_OLD, SEARCH_NEW)
    compile(new, "server.py", "exec")
    shutil.copy2(srv, srv.with_name("server.py.bak-mnemosyne-guide-submit"))
    shutil.copy2(STACK / "mcp" / "mnemo.py", STACK / "mcp" / "mnemo.py.bak-mnemosyne-guide-submit")
    srv.write_text(new)
    shutil.copy2(HOOKS / "mnemo.py", STACK / "mcp" / "mnemo.py")
    print("patched mcp/server.py (+mnemosyne_guide_submit, mnemosyne_guides, mnemosyne_topics; tags in search_cards)"
          " and updated mcp/mnemo.py; now rebuild mcp and mcp-local")


if __name__ == "__main__":
    main()
