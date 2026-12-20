import datetime as dt
import json

from vtuber import winners


def _note(d, code, transcript, title="A reel"):
    (d / f"some-slug-{code}.md").write_text(
        f"---\nshortcode: {code}\n---\n\n# {title}\n\n## Summary\nx\n\n## Transcript\n{transcript}\n\n## On screen\ny\n",
        encoding="utf-8")


def test_split_is_against_the_creators_own_median():
    views = {f"c{i}": 1000 for i in range(8)} | {"big": 5000, "flop": 400}
    mid, top, weak = winners.split(views)
    assert mid == 1000
    assert [r[0] for r in top] == ["big"] and [r[0] for r in weak] == ["flop"]


def test_too_few_reels_means_no_ranking():
    assert winners.split({"a": 10, "b": 99999}) == (0, [], [])


def test_note_for_reads_title_and_opening(tmp_path):
    _note(tmp_path, "AbC_12-x", "Turns out most clinics close at lunch and nobody answers the phone then.", "Lunch gap")
    n = winners.note_for("AbC_12-x", tmp_path)
    assert n["title"] == "Lunch gap" and n["opening"].startswith("Turns out most clinics")
    assert winners.note_for("../etc", tmp_path) is None and winners.note_for("missing", tmp_path) is None


def test_only_verbatim_hooks_survive():
    top = [{"opening": "Turns out, vibe-coded landing pages watch the user scroll. Level one.", "x": 4.0,
            "views": 90000, "creator": "a", "url": "u"}]
    d = {"hooks": [{"n": 1, "hook": "Turns out, vibe-coded landing pages watch the user scroll.", "shape": "s"},
                   {"n": 1, "hook": "Landing pages now spy on every visitor you get.", "shape": "made up"},
                   {"n": 7, "hook": "Turns out", "shape": "bad index"}]}
    kept = winners.real_hooks(d, top)
    assert [h["shape"] for h in kept] == ["s"]


def test_stale_or_missing_playbook_is_ignored(tmp_path):
    p = tmp_path / "playbook.json"
    assert winners.load(path=p) is None
    p.write_text(json.dumps({"date": "2026-12-01", "patterns": [{"name": "n", "what": "w"}]}), encoding="utf-8")
    assert winners.load(dt.date(2026, 12, 18), p)
    assert winners.load(dt.date(2027, 3, 1), p) is None


def test_brief_feeds_hookwriter():
    d = {"date": "2026-12-18", "patterns": [{"name": "Level ladder", "what": "Count up levels."}],
         "hooks": [{"hook": "Turns out X.", "x": 5.2, "shape": "surprise"}], "avoid": ["slow intro"]}
    b = winners.brief(d)
    assert "Level ladder" in b and "5.2x" in b and "slow intro" in b and "FACTS" in b
    assert winners.brief(None) == ""


def test_topic_search_hits_join_the_winners(tmp_path):
    notes = tmp_path / "notes"; notes.mkdir()
    _note(notes, "TopicHit1", "Nobody tells you this but voice agents now pick up in under a second flat.", "Voice")
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"niche": {"ai voice agent": {"date": "2026-12-18", "hits": [
        {"code": "TopicHit1", "owner": "maker.ai", "plays": 90000, "x": 6.2},
        {"code": "NoNote99", "owner": "x", "plays": 5, "x": 3.0}]}}}), encoding="utf-8")
    top, weak = winners.gather([], state, notes, log=lambda *_: None)
    assert [t["code"] for t in top] == ["TopicHit1"] and top[0]["x"] == 6.2 and weak == []


def test_silent_reel_uses_the_text_on_screen(tmp_path):
    note = ('# Facepalm\n\n## Transcript\nOutro Music\n\n## On screen\n**Frame 1** a "facepalm" pose\n'
            '*   **Text:** "When bro says he won\u2019t buy a Claude plan"\n\n#research\n')
    (tmp_path / "x-Silent01.md").write_text(note, encoding="utf-8")
    assert winners.note_for("Silent01", tmp_path)["opening"] == "When bro says he won\u2019t buy a Claude plan"
    (tmp_path / "x-Nothing1.md").write_text("# T\n\n## Transcript\nla la\n\n## On screen\nA desk.\n", encoding="utf-8")
    assert winners.note_for("Nothing1", tmp_path) is None
