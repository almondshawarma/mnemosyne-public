"""Study materials for chats (2026-12-02): adds the read-only mnemosyne_study to every Helios MCP instance: per course,
the next exam's sheet (the provided formula sheet, or his own cheat sheet when the course allows one), its cram
sheet, and every study material by role (GET /study/materials, built from Paperless by materials.py). A chat
proposing a study session links these in the calendar block (the mnemosyne-exam skill, section 7). The propose token
is enough. Backs up to *.bak-mnemosyne-study and refuses to run twice."""
import shutil
import sys
from pathlib import Path

STACK = Path.home() / "helios" / "stack"
HOOKS = Path.home() / "helios" / "mnemosyne" / "ops" / "helios-hooks"
ANCHOR = "    if mnemo.can_approve():\n"
TOOLS = '''    @mcp.tool()
    def mnemosyne_study(course: str = "", exam: str = "") -> dict:
        """Aman's study materials, as his /study page shows them: per course (PHYS207, ...), the exam ahead, the
        course's sheet rule (provided / own / none), `sheet` (the formula sheet handed out in the room, or his own
        cheat sheet; `why` says which, or that an earlier exam's stands in), `cram` (his last-look sheet), and every
        material for that exam grouped by role (formula-sheet, cheat-sheet, cram-sheet, study-set, practice, key,
        review, reference), with `earlier` holding other exams' and graded work. Each item has `url` (the PDF itself,
        add #page=N), `details` (its Paperless page), pages, versions, `jump` (where to open it: a set's sections,
        then its solutions and cram sheet, each with its page link), and `outline` (every bookmark in the PDF).
        `exam` picks one exam ("Final", "Exam II") instead of the next. Use it before proposing a study session or
        calendar block: link the sheet and the sections to work, never a file path. Read-only; materials are filed
        by Aman or a Claude Code session (scripts/study_file.py)."""
        return mnemo.study(course, exam)

'''


def main() -> None:
    srv = STACK / "mcp" / "server.py"
    text = srv.read_text()
    if "mnemosyne_study" in text:
        sys.exit("already patched")
    if text.count(ANCHOR) != 1:
        sys.exit(f"abort: anchor found {text.count(ANCHOR)} times")
    new = text.replace(ANCHOR, TOOLS + ANCHOR)
    compile(new, "server.py", "exec")
    shutil.copy2(srv, srv.with_name("server.py.bak-mnemosyne-study"))
    shutil.copy2(STACK / "mcp" / "mnemo.py", STACK / "mcp" / "mnemo.py.bak-mnemosyne-study")
    srv.write_text(new)
    shutil.copy2(HOOKS / "mnemo.py", STACK / "mcp" / "mnemo.py")
    print("patched mcp/server.py (+mnemosyne_study) and updated mcp/mnemo.py; now rebuild mcp and mcp-local")


if __name__ == "__main__":
    main()
