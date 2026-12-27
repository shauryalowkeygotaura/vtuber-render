import os

from scripts import hunt_local


def test_only_a_living_hunt_holds_the_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(hunt_local, "LOCK", tmp_path / "lock")
    assert not hunt_local.locked()
    hunt_local.LOCK.write_text(str(os.getpid()))
    assert hunt_local.locked()
    hunt_local.LOCK.write_text("999999999")
    assert not hunt_local.locked()


def test_a_topic_without_a_clip_does_not_stop_the_day(tmp_path, monkeypatch):
    for n in ("01-a", "02-b", "03-c"):
        (tmp_path / f"{n}.txt").write_text("point\nfacts")
    (tmp_path / "state.json").write_text('{"01-a.txt": 1}')
    for k, v in {"TOPICS": tmp_path, "QUEUE": tmp_path / "queue", "STATE": tmp_path / "state.json", "LOG": tmp_path / "log"}.items():
        monkeypatch.setattr(hunt_local, k, v)
    monkeypatch.setattr(hunt_local, "git", lambda *a: type("R", (), {"returncode": 0})())
    monkeypatch.setattr(hunt_local.shutil, "which", lambda x: x)
    monkeypatch.setattr(hunt_local, "run", lambda *a, **k: type("R", (), {"stdout": "", "returncode": 0})())   # no reel today yet
    tried = []
    monkeypatch.setattr(hunt_local, "_one", lambda f, q, d: tried.append(f.name) or (0 if f.name == "03-c.txt" else 1))
    assert hunt_local._hunt(False) == 0 and tried == ["02-b.txt", "03-c.txt"]
