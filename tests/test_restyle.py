"""anki_apply.restyle: the M-* types' CSS moves to the Helios look on a fixture collection, never the real one."""
import sys
from pathlib import Path

from anki.collection import Collection

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from anki_apply import NOTETYPES, notetypes, restyle


def old_css(files: str | list[str]) -> str:
    return "".join((NOTETYPES / "before" / f).read_text(encoding="utf-8").replace("\r\n", "\n")
                   for f in ([files] if isinstance(files, str) else files))


def test_restyle_changes_only_css_and_only_from_the_committed_before(tmp_path: Path) -> None:
    import json
    col = Collection(str(tmp_path / "c.anki2"))
    try:
        notetypes(col, dry_run=False)
        specs = {(s := json.loads(p.read_text(encoding="utf-8")))["name"]: s for p in NOTETYPES.glob("*.json")}
        for name, spec in specs.items():          # the collection as Desktop has it today: the old look
            m = col.models.by_name(name)
            assert m is not None
            m["css"] = old_css(spec["css"])
            col.models.update_dict(m)
        hand = col.models.by_name("M-Ear")
        assert hand is not None
        hand["css"] = hand["css"] + "\n.mine { color: red; }"   # an edit Aman made on Desktop
        col.models.update_dict(hand)
        shape = {n: ([f["name"] for f in m["flds"]], [(t["qfmt"], t["afmt"]) for t in m["tmpls"]])
                 for n in specs if (m := col.models.by_name(n))}
        scm = col.db.scalar("select scm from col")  # pyright: ignore[reportOptionalMemberAccess]

        dry = restyle(col)
        assert dry["dry_run"] and dry["restyled"] == [] and dry["fonts_stored"] == []
        assert sorted(dry["to_restyle"]) == sorted(set(specs) - {"M-Ear"}) and dry["drift"] == ["M-Ear"]
        assert len(dry["fonts_to_store"]) == 4
        assert col.models.by_name("M-Basic")["css"] == old_css("shared.css"), "a dry run changes nothing"  # type: ignore[index]

        done = restyle(col, dry_run=False)
        assert sorted(done["restyled"]) == sorted(dry["to_restyle"]) and done["drift"] == ["M-Ear"]
        for f in done["fonts_stored"]:
            assert (Path(col.media.dir()) / f).read_bytes() == (NOTETYPES / "fonts" / f).read_bytes()
        basic = col.models.by_name("M-Basic")
        assert basic is not None and "#0A0A0F" in basic["css"] and "_sourceserif4-regular.woff2" in basic["css"]
        assert "#E88C2A" in col.models.by_name("M-Occlusion")["css"]  # type: ignore[index]
        assert ".mine" in col.models.by_name("M-Ear")["css"], "drift is left alone"  # type: ignore[index]
        shape_after = {n: ([f["name"] for f in m["flds"]], [(t["qfmt"], t["afmt"]) for t in m["tmpls"]])
                       for n in specs if (m := col.models.by_name(n))}
        assert shape_after == shape, "fields and templates untouched"
        scm_after = col.db.scalar("select scm from col")  # pyright: ignore[reportOptionalMemberAccess]
        assert scm_after == scm, "no schema change: the next sync is a normal one"

        again = restyle(col, dry_run=False)
        assert again["restyled"] == [] and again["fonts_stored"] == [] and "M-Basic" in again["done"]
    finally:
        col.close()
