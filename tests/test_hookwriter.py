from vtuber import hookwriter as hw

GOOD = {"shape": "which", "hook": "Which receptionist books more calls, the $500 one or mine?",
        "question": "which one wins", "promise": "I'll show you at the end.", "answer": "Mine books more calls.", "twist": "built for $0",
        "script": "Which receptionist books more calls, the $500 one or mine? I'll show you at the end. " + "word " * 70 + "end. Mine books more calls. Now comment ZERO and I'll send it.",
        "slug": "zero-dollar-receptionist"}


def test_good_draft_passes():
    assert hw.check(GOOD, facts="the $500 one") == []


def test_each_rule_is_enforced():
    bad = dict(GOOD, hook="x " * 20, question="", shape="nope", script="Short — no cta")
    probs = " | ".join(hw.check(bad))
    for part in ("start with the hook", "max 14", "viewer question", "words, want", "dash", "comment CTA", "shape"):
        assert part in probs, part


def test_queue_writes_dated_safe_slug(tmp_path, monkeypatch):
    import datetime as dt
    monkeypatch.setattr(hw, "QUEUE", tmp_path)
    p = hw.queue(dict(GOOD, slug="../../Evil Name!!"), dt.date(2026, 12, 3))
    assert p.parent == tmp_path and p.name == "2026-12-03-evil-name.txt"


def test_invented_numbers_and_spaced_dash_are_rejected():
    d = dict(GOOD, script=GOOD["script"].replace("word word", "we saved $0.02 over 3,200 minutes - wow", 1))
    probs = " | ".join(hw.check(d, facts="costs $0 a minute"))
    assert "invented" in probs and "0.02" in probs and "3,200" in probs and "dash" in probs
    assert hw.check(GOOD, facts="the $500 one") == []


def test_spelled_numbers_count_too():
    d = dict(GOOD, script=GOOD["script"].replace("word word", "ten calls a minute", 1))
    assert any("ten" in p for p in hw.check(d, facts="the $500 one"))


def test_queue_refuses_blank_gaps(tmp_path, monkeypatch):
    import pytest
    from vtuber import hookwriter
    monkeypatch.setattr(hookwriter, "QUEUE", tmp_path)
    with pytest.raises(ValueError):
        hookwriter.queue({"slug": "x", "script": "It saves [blank] a month."})
    assert not list(tmp_path.iterdir())


def test_promise_comes_early_and_the_reward_is_last():
    vow = "Stay, the answer is at the end."
    s = f"Who wins? {vow} Mine is free. " + "word " * 20 + "end. The free one books more. Comment ZERO and I'll send it."
    assert hw.answer_problems("The free one books more.", s, vow) == []
    for bad, why in (("", "no answer"), ("The free one", "full sentence"), ("Mine is free.", "last sentence"),
                     ("Comment ZERO and I'll send it.", "CTA")):
        assert why in hw.answer_problems(bad, s, vow)[0]
    for missing in ("", "I promise something else.", "The free one books more."):
        assert "no promise" in hw.answer_problems("The free one books more.", s, missing)[0]


def test_the_answer_must_not_repeat_an_earlier_line():
    from vtuber import hookwriter as h
    old = {"script": "The normal way: the AI reads flat text, so it all sounds the same. I tag every line. Because they read flat text without emotion tags. Comment ROBOT and I send it.",
           "answer": "Because they read flat text without emotion tags."}
    assert "repeats" in h.repeat_problems(old)[0]
    new = {**old, "script": old["script"].replace("Because they read flat text without emotion tags.", "Nobody tells them how to feel."), "answer": "Nobody tells them how to feel."}
    assert h.repeat_problems(new) == []
