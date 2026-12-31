"""Steps of render.yml run exactly as the workflow has them, against a throwaway repository."""
import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

FLOW = (Path(__file__).parents[1] / ".github/workflows/render.yml").read_text(encoding="utf-8")
BASH = next((b for b in (r"C:\Program Files\Git\bin\bash.exe", shutil.which("bash")) if b and Path(b).exists()), None)
needs_bash = pytest.mark.skipif(not BASH, reason="needs bash")


def block(name: str) -> str:
    """One step, from its name to the next step."""
    return re.split(r"\n      (?:- |# )", FLOW.split(f"- name: {name}\n")[1])[0] + "\n"


def script(name: str) -> str:
    return re.sub(r"\$\{\{.*?\}\}", "7", textwrap.dedent(block(name).split("run: |\n")[1]))


def git(where, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=where, check=True, capture_output=True, text=True).stdout


def bash(code: str, cwd: Path, **env):
    f = cwd.parent / "step.sh"
    f.write_text(code, newline="\n", encoding="utf-8")
    return subprocess.run([BASH, "../step.sh"], cwd=cwd, env={**os.environ, **env}, capture_output=True, text=True, timeout=60)


@pytest.fixture
def repo(tmp_path):
    """(origin, the owner's checkout, the runner's checkout). The owner pushed while the reel was drawn."""
    git(tmp_path, "init", "-q", "--bare", "-b", "main", "origin.git")
    git(tmp_path, "clone", "-q", "origin.git", "owner")
    owner, runner = tmp_path / "owner", tmp_path / "runner"
    for f, text in {"scripts/queue/README.md": "r", "scripts/queue/a.txt": "A", "scripts/queue/a.stitch": "clip:a.mp4", "scripts/topics/01-t.txt": "t",
                    "scripts/done/old.txt": "old", "scripts/stitch-used.jsonl": "{}\n"}.items():
        (owner / f).parent.mkdir(parents=True, exist_ok=True)
        (owner / f).write_text(text, newline="\n")
    git(owner, "add", "."); git(owner, "commit", "-qm", "one"); git(owner, "push", "-q", "origin", "HEAD:main")
    git(tmp_path, "clone", "-q", "--depth", "1", (tmp_path / "origin.git").as_uri(), "runner")       # as actions/checkout does
    (owner / "scripts/queue/b.txt").write_text("B")
    git(owner, "add", "."); git(owner, "commit", "-qm", "two"); git(owner, "push", "-q", "origin", "HEAD:main")
    return tmp_path / "origin.git", owner, runner


def files(origin):
    return git(origin, "ls-tree", "-r", "--name-only", "main").split()


@needs_bash
def test_a_push_during_the_render_does_not_lose_that_the_script_is_done(repo):
    origin, _, runner = repo
    r = bash(script("Mark queued script done"), runner, QUEUED="scripts/queue/a.txt", QUEUED_STITCH="scripts/queue/a.stitch")
    assert r.returncode == 0, r.stderr
    have = files(origin)
    assert "scripts/done/a.txt" in have and "scripts/queue/a.txt" not in have and "scripts/queue/b.txt" in have


@needs_bash
def test_a_push_at_the_last_second_does_not_lose_the_hunt(repo):
    """The owner's push lands between our pull and our push: the first push is refused once."""
    origin, _, runner = repo
    (runner / "scripts/queue/h.txt").write_text("H")
    refuse = "git() { if [ \"$1\" = push ] && [ ! -e ../refused ]; then touch ../refused; return 1; fi; command git \"$@\"; }\n"
    r = bash(refuse + script("Save hunt (used clips + script)"), runner, HUNTED="scripts/queue/h.txt", TOPIC_FILE="scripts/topics/01-t.txt")
    assert r.returncode == 0, r.stderr
    have = files(origin)
    assert "scripts/done/h.txt" in have and "scripts/topics/01-t.txt" not in have and "scripts/queue/b.txt" in have


@needs_bash
@pytest.mark.parametrize("commit, done", [
    ("hunt: 2026-12-31-reel (run 69)", True),
    ("render: 2026-12-04-free-ai-receptionist done (run 70)", True),
    ("hunt: queue 2026-12-04-zero-dollar-voice-receptionist.txt", False),       # hunt_local.py: queued, not made
    ("render: review issue + job summary per scheduled reel; Orpheus only", False),      # the owner's own commit
])
def test_the_second_try_stops_only_for_a_reel_that_was_made(tmp_path, commit, done):
    work = tmp_path / "w"
    work.mkdir()
    r = bash(f"gh() {{ echo '{commit}'; }}\n" + script("Validate inputs"), work, RETRY="true", AUTO="true", HAS_GROQ="false",
             GITHUB_REPOSITORY="o/r", GITHUB_ENV="env.txt")
    assert r.returncode == 0, r.stderr
    assert ("already done" in r.stdout) is done


@needs_bash
def test_a_refused_review_issue_does_not_fail_a_finished_reel(tmp_path):
    """The steps after it write down that the reel is made; they only run when nothing failed."""
    work = tmp_path / "w"
    (work / "scripts/topics").mkdir(parents=True)
    r = bash("gh() { echo 'HTTP 502' >&2; return 1; }\n" + script("Summary + review issue"), work, OUTCOME="success", IN_NAME="x",
             ARTIFACT_URL="u", RUN_URL="u", GITHUB_REPOSITORY_OWNER="o", GITHUB_STEP_SUMMARY="sum.md", AUTO="true", RETRY="false")
    assert r.returncode == 0, r.stderr


def test_a_run_that_waited_reads_the_queue_as_it_is_now():
    """actions/checkout takes the commit that started the run. A run that waited behind another one then still saw the script the
    first run had finished in scripts/queue/, and made that reel again."""
    assert re.search(r"actions/checkout@v4\n        with:\n          ref: \$\{\{ github\.ref_name \}\}", FLOW)


def test_a_failed_run_leaves_nothing_that_looks_like_a_finished_reel():
    """scripts/batch.py takes every artifact that is not called test-..., and one without a reel cost the day its upload folder."""
    ups = [u.split("\n      - name:")[0] for u in FLOW.split("- uses: actions/upload-artifact@v4")[1:]]
    for u in ups:
        assert "name: test-" in u or not re.search(r"if:.*(always|failure)\(\)", u)
    assert any("name: test-" in u and "edits/" in u for u in ups)         # the plan of a refused reel is still kept
