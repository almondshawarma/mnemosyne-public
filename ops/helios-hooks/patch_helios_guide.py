"""Guide tooling (2026-11-15, the mnemosyne-guide skill's document canon §1, §4, §7): adds the read-only
mnemosyne_search_questions to every Helios MCP instance (Aman's questions on a topic, across every course), and says in
the descriptions of mnemosyne_doc_read, mnemosyne_book_read, and mnemosyne_book_search that each page or hit now carries
`url` (Paperless's preview, or Calibre-Web's reader, opened at that page) and, for documents, the lecturer from
config. The propose token is enough. Backs up to *.bak-mnemosyne-guide and refuses to run twice."""
import shutil
import sys
from pathlib import Path

STACK = Path.home() / "helios" / "stack"
HOOKS = Path.home() / "helios" / "mnemosyne" / "ops" / "helios-hooks"
ANCHOR = "    if mnemo.can_approve():\n"
TOOLS = '''    @mcp.tool()
    def mnemosyne_search_questions(topic: str, course: str = "", status: str = "open", limit: int = 20) -> dict:
        """Aman's own questions on a topic ("Hermitian eigenvalues", "wave packet width"), from EVERY course unless
        `course` names one: the ones he wrote on his slides and the ones logged in sessions. Each has its course,
        lecture, his words, a sharper version, the answer when there is one, and `url` (the slide in Paperless).
        `status`: open (default), answered, carded, dropped, or all. Answer the open ones wherever the topic comes
        up (a guide, a tutoring session)."""
        return mnemo.search_questions(topic, course, status, limit)

'''
DOCSTRINGS = [
    ('''        a snippet, and a citation. Leave `book` empty to search them all. Follow up with mnemosyne_book_read."""
''', '''        a snippet, a citation, and `url` (Calibre-Web's reader at that PDF page: link citations to it). Leave
        `book` empty to search them all. Follow up with mnemosyne_book_read."""
'''),
    ('''        ("p 39-47"). Returns the printed text page by page with printed page numbers and a citation ("cite"). Page
        images come too when the book's text can't carry the math (images="auto"); "yes" or "no" to force."""
''', '''        ("p 39-47"). Returns the printed text page by page with printed page numbers, PDF pages, and `url` (Calibre-Web
        at that page: what a citation links to), a citation ("cite"), the Calibre id, and the book's edition_note
        (where his copy's chapters differ from his courses'). Page images come too when the book's text can't carry
        the math (images="auto"); "yes" or "no" to force."""
'''),
    ('''        by its id from mnemosyne_exam_pack: up to 12 pages a call ("1-12", then what `more` says), as text plus page
        images, since his handwriting and the figures are on the images. Only course documents."""
''', '''        by its id from mnemosyne_exam_pack: up to 12 pages a call ("1-12", then what `more` says), as text plus page
        images, since his handwriting and the figures are on the images. Each page has `url` (Paperless's preview at
        that page: what a citation links to), and the result names the course and its `lecturer` from config (use
        that, never the document's correspondent). Only course documents."""
'''),
]


def main() -> None:
    srv = STACK / "mcp" / "server.py"
    text = srv.read_text()
    if "mnemosyne_search_questions" in text:
        sys.exit("already patched")
    if text.count(ANCHOR) != 1:
        sys.exit(f"abort: anchor found {text.count(ANCHOR)} times")
    for old, _new in DOCSTRINGS:
        if text.count(old) != 1:
            sys.exit(f"abort: a docstring this patch expects isn't there once: {old.strip()[:60]!r}")
    new = text.replace(ANCHOR, TOOLS + ANCHOR)
    for old, repl in DOCSTRINGS:
        new = new.replace(old, repl)
    compile(new, "server.py", "exec")
    shutil.copy2(srv, srv.with_name("server.py.bak-mnemosyne-guide"))
    shutil.copy2(STACK / "mcp" / "mnemo.py", STACK / "mcp" / "mnemo.py.bak-mnemosyne-guide")
    srv.write_text(new)
    shutil.copy2(HOOKS / "mnemo.py", STACK / "mcp" / "mnemo.py")
    print("patched mcp/server.py (+mnemosyne_search_questions; url in doc and book tools) and updated mcp/mnemo.py;"
          " now rebuild mcp and mcp-local")


if __name__ == "__main__":
    main()
