"""A long-form story is one take: every scene hands over to the next, and a clip is redrawn exactly when it must be."""
import importlib.util
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_story", ROOT / "scripts/build_story.py")
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)


def test_every_scene_has_a_way_out_of_it():
    for f in (ROOT / "scenes/stories").glob("*.js"):
        if f.name == "kit.js":
            continue
        shots = [n for n in bs.names(f.stem) if n != "thumb"]
        rows = re.findall(r'^  (\w+): \{ way: "(\w+)", (.*) \},$', f.read_text("utf-8").partition("export const LINKS")[2], re.M)
        assert [n for n, _, _ in rows] == shots[:-1]
        for name, way, boxes in rows:
            assert re.findall(r"([ab]): \[", boxes) == {"in": ["a"], "out": ["b"], "with": ["a", "b"]}[way], name


def test_only_a_changed_scene_and_its_neighbours_are_redrawn(monkeypatch):
    src = {"": "kit", "a": "1", "b": "2", "c": "3", "d": "4"}
    monkeypatch.setattr(bs, "parts", lambda _: src)
    take = [("a", 30), ("b", 40), ("c", 50), ("d", 60)]
    before = [r[3] for r in bs.plan("t", take)]
    src["a"] = "new"
    assert [x == y[3] for x, y in zip(before, bs.plan("t", take))] == [False, False, True, True]
    src["a"] = "1"
    assert [x == y[3] for x, y in zip(before, bs.plan("t", [*take[:3], ("d", 61)]))] == [True, True, False, False]
    assert "prev=a&prevdur=1.000000&next=c&nextdur=1.666667" in bs.plan("t", take)[1][1]
