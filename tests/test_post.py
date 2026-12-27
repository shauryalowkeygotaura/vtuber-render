"""The poster against a pretend Meta: nothing here touches the internet."""
import datetime as dt
import json

import pytest
import requests

from scripts import meta_connect, post

NOW = dt.datetime(2026, 12, 28, 18, 5, tzinfo=post.IST)
ACC, NAME = "revengine.notes", "2026-12-26-my-reel"
PAGE = {"page_id": "11", "ig_id": "22", "token": "SECRET-TOKEN"}


class Meta:
    """Answers like Meta. `lose` drops the answer of a call after doing it; `error` refuses it."""

    def __init__(self, monkeypatch):
        self.calls, self.ig, self.fb, self.lose, self.error = [], "IN_PROGRESS", "not_started", "", {}
        monkeypatch.setattr(post.requests, "request", self)

    def __call__(self, method, url, headers=None, data=None, params=None, timeout=None):
        assert "SECRET" not in url + str(params)
        step = ("ig-upload" if "ig-api-upload" in url else "fb-upload" if "video-upload" in url else "ig-publish" if url.endswith("media_publish")
                else "ig-create" if url.endswith("/22/media") else f"fb-{data['upload_phase']}" if url.endswith("video_reels")
                else {"status_code": "ig-status", "status": "fb-status"}.get((params or {}).get("fields"), "link"))
        self.calls.append(step)
        r = requests.Response()
        r.status_code, out = 200, {"success": True}
        if step in self.error:
            r.status_code, out = 400, {"error": {"code": self.error[step], "message": "no"}}
        elif step == "ig-create":
            assert data["upload_type"] == "resumable" and data["media_type"] == "REELS"
            out = {"id": "33"}
        elif step == "ig-upload":
            assert headers["Authorization"].startswith("OAuth ") and headers["file_size"] == "5"
            self.ig = "FINISHED"
        elif step == "ig-status":
            out = {"status_code": self.ig}
        elif step == "ig-publish":
            self.ig, out = "PUBLISHED", {"id": "44"}
        elif step == "fb-start":
            out = {"video_id": "55"}
        elif step == "fb-finish":
            self.fb = "complete"
        elif step == "fb-status":
            out = {"status": {"video_status": "processing", "publishing_phase": {"status": self.fb}}}
        elif step == "link":
            out = {"permalink": "https://www.instagram.com/reel/x/"}
        if step == self.lose:
            self.lose = ""
            raise requests.ConnectionError("SECRET-TOKEN")
        r._content = json.dumps(out).encode()
        return r


@pytest.fixture
def meta(monkeypatch):
    return Meta(monkeypatch)


@pytest.fixture
def root(tmp_path):
    add(tmp_path)
    return tmp_path


def add(root, name=NAME, when="next", to="instagram, facebook, snapchat", sub="ready", account=ACC):
    d = root / ACC / sub / name
    d.mkdir(parents=True)
    (d / "reel.mp4").write_bytes(b"video")
    (d / "post.txt").write_text(f"ACCOUNT: {account}\nPOST TO: {to}\nWHEN: {when}\nCOVER: 2.5\nTAGS: #a\nSNAPCHAT: short\nCAPTION:\nHello\nWHEN: not a field\n", encoding="utf-8")
    return d


def go(root, now=NOW, live=True, page=PAGE):
    return "\n".join(post.run_account(root, ACC, page, now, live, sleep=lambda _: None))


def test_posts_everywhere_once_then_files_it_away(root, meta):
    out = go(root)
    done = root / ACC / "posted" / NAME
    assert "instagram posted https://www.instagram.com/reel/x/" in out and "facebook posted https://www.facebook.com/reel/55" in out
    assert done.is_dir() and not (root / ACC / "ready" / NAME).exists()
    assert (root / ACC / "log.txt").read_text().count("POSTED") == 2 and "short" in (root / "snapchat-todo.md").read_text()
    add(root, "2026-12-27-second")
    assert "nothing due" in go(root)                                  # one a day
    assert "posted" in go(root, NOW + dt.timedelta(days=1))


def test_a_dry_run_touches_nothing(root, meta):
    assert "would post" in go(root, live=False)
    assert not meta.calls and not (root / ACC / "log.txt").exists() and (root / ACC / "ready" / NAME).is_dir()


@pytest.mark.parametrize("step", ["ig-publish", "fb-finish", "ig-upload", "fb-upload", "link", "fb-status"])
def test_a_lost_answer_never_posts_twice(root, meta, step):
    meta.lose = step
    first = go(root)
    assert "SECRET" not in first
    go(root)
    assert meta.calls.count("ig-publish") == 1 and meta.calls.count("fb-finish") == 1
    assert (root / ACC / "posted" / NAME).is_dir()


def test_a_refusal_fails_one_platform_only_and_is_not_retried(root, meta):
    meta.error = {"ig-create": 100}
    assert "facebook posted" in go(root)
    assert "nothing due" in go(root, NOW + dt.timedelta(days=1)) and meta.calls.count("ig-create") == 1
    assert "FAILED | instagram" in (root / ACC / "log.txt").read_text() and (root / ACC / "ready" / NAME).is_dir()


def test_a_blocked_account_stops_everything(root, meta):
    meta.error = {"ig-create": 368}
    with pytest.raises(SystemExit):
        go(root)
    assert "368" in (root / "STOP.txt").read_text() and "fb-start" not in meta.calls


def test_a_busy_meta_is_tried_again_next_time(root, meta):
    meta.error = {"fb-finish": 4}
    go(root)
    meta.error = {}
    assert "facebook posted" in go(root) and meta.calls.count("ig-publish") == 1


def test_waits_for_the_slot_and_exact_times(tmp_path, meta):
    add(tmp_path, "a-next")
    add(tmp_path, "b-exact", when="2026-12-28 09:00")
    add(tmp_path, "c-later", when="2026-12-30 09:00")
    morning = NOW.replace(hour=8)
    assert post.pick(tmp_path / ACC, morning, "18:00") is None
    assert post.pick(tmp_path / ACC, NOW.replace(hour=10), "18:00").name == "b-exact"


def test_drafts_and_the_wrong_account_are_never_posted(tmp_path, meta):
    add(tmp_path, sub="drafts")
    assert "nothing due" in go(tmp_path)
    add(tmp_path, account="shauryascales")
    assert "PROBLEM" in go(tmp_path) and not meta.calls


def test_not_connected_posts_nothing_and_keeps_the_reel(root, meta):
    assert "not connected" in go(root, page=None)
    assert not meta.calls and (root / ACC / "ready" / NAME).is_dir()


def test_connect_matches_pages_by_instagram_name():
    ok = {"id": "1", "name": "A", "access_token": "t", "tasks": ["CREATE_CONTENT"], "instagram_business_account": {"id": "2", "username": ACC}}
    found, notes = meta_connect.match([ok, {"id": "3", "name": "Other"}, {**ok, "tasks": [], "instagram_business_account": {"id": "4", "username": "revengineee"}}])
    assert set(found) == {ACC} and found[ACC]["ig_id"] == "2"
    assert sum("MISSING" in n for n in notes) == 2
