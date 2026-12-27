import os

from scripts import hunt_local


def test_only_a_living_hunt_holds_the_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(hunt_local, "LOCK", tmp_path / "lock")
    assert not hunt_local.locked()
    hunt_local.LOCK.write_text(str(os.getpid()))
    assert hunt_local.locked()
    hunt_local.LOCK.write_text("999999999")
    assert not hunt_local.locked()
