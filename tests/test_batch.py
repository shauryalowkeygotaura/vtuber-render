import pytest

from scripts import batch
from test_post import ACC, NAME, NOW, add


def test_the_batch_has_the_video_the_captions_and_a_done_button(tmp_path):
    add(tmp_path)
    assert batch.build(tmp_path, NOW)[0] == [ACC]
    t = tmp_path / "today"
    page = (t / "index.html").read_text(encoding="utf-8")
    assert (t / f"{ACC}.mp4").read_bytes() == b"video" and "Hello" in page and "short" in page
    assert f"--done {ACC}" in (t / f"DONE {ACC}.cmd").read_text(encoding="utf-8")


def test_a_reel_comes_back_until_it_is_marked_done(tmp_path):
    add(tmp_path)
    batch.build(tmp_path, NOW)
    assert batch.build(tmp_path, NOW.replace(day=29))[0] == [ACC]
    batch.done(tmp_path, ACC, NOW.replace(day=29))
    assert (tmp_path / ACC / "posted" / NAME).is_dir() and "POSTED | by hand" in (tmp_path / ACC / "log.txt").read_text()
    with pytest.raises(SystemExit):
        batch.done(tmp_path, ACC, NOW)
    add(tmp_path, "z-second")
    assert batch.build(tmp_path, NOW.replace(day=29))[0] == []            # one a day
    assert batch.build(tmp_path, NOW.replace(day=30))[0] == [ACC]
    assert not (tmp_path / ACC / "ready" / NAME).exists()


def test_drafts_and_later_dates_stay_out(tmp_path):
    add(tmp_path, sub="drafts")
    add(tmp_path, "later", when="2026-12-30 15:00")
    ready, notes = batch.build(tmp_path, NOW)
    assert ready == [] and "1 in drafts" in notes[0]


def test_captions_cannot_break_the_page(tmp_path):
    d = add(tmp_path)
    p = d / "post.txt"
    p.write_text(p.read_text(encoding="utf-8").replace("Hello", "</textarea><script>x</script>"), encoding="utf-8")
    batch.build(tmp_path, NOW)
    assert "<script>x" not in (tmp_path / "today" / "index.html").read_text(encoding="utf-8")
