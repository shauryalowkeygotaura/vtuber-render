from vtuber import hookhunt, hookwriter


def test_candidate_lines_are_whole_sentences_anywhere_in_the_horizon():
    segs = [{"start": 0, "end": 1.0, "text": "My name is Alex."},              # too short
            {"start": 12.0, "end": 15.5, "text": "AI will replace every receptionist."},
            {"start": 15.5, "end": 25.0, "text": "And here is a very long rambling sentence."},  # too long
            {"start": 50.0, "end": 53.0, "text": "Past the horizon."}]
    lines = hookhunt.candidate_lines(segs)
    assert (11.9, 15.5, "AI will replace every receptionist.") in lines   # no tail pad
    assert all(t != "Past the horizon." for _, _, t in lines)
    assert all(1.5 <= e - s - 0.1 <= hookhunt.MAX_LINE for s, e, _ in lines)


def test_candidate_lines_never_end_mid_thought():
    # the 2026-12-03 failure: "...or speak" was cut mid-sentence
    segs = [{"start": 0, "end": 4.4, "text": "Imagine running a company like this, or speak"}]
    assert hookhunt.candidate_lines(segs) == []


def test_used_log_round_trip(tmp_path, monkeypatch):
    monkeypatch.setattr(hookhunt, "USED", tmp_path / "used.jsonl")
    hookhunt.mark_used({"id": "abcdefghijk", "claim": "c"}, "Receptionists cost lakhs? Mine costs nothing.")
    assert hookhunt.used() == {"abcdefghijk"}
    assert hookhunt.used_hooks() == ["Receptionists cost lakhs? Mine costs nothing."]


def test_stale_hooks_rejected():
    assert hookwriter.stale("Everyone says AI receptionists cost a fortune.", [])
    assert hookwriter.stale("AI receptionists cost a fortune? Not mine.", ["AI receptionists cost a fortune? Not this one."])
    assert hookwriter.stale("A front desk that never sleeps costs zero rupees.", ["Which agent books more calls?"]) == ""


def test_window_never_starts_mid_sentence():
    from vtuber.hookhunt import candidate_lines
    segs = [{"start": 10.4, "end": 14.2, "text": "Bot Gasker wants to know"},
            {"start": 14.2, "end": 18.2, "text": "if GPT-4O is capable of real-time translation."},
            {"start": 18.2, "end": 21.0, "text": "Mark, you want to try this one?"}]
    texts = [t for _, _, t in candidate_lines(segs)]
    assert not any(t.startswith("if GPT") for t in texts)
    assert "Mark, you want to try this one?" in texts


def test_spelled_number_in_facts_allows_digits():
    from vtuber.hookwriter import check
    d = {"hook": "Zero bucks?", "script": "Zero bucks? It costs $0 a minute. comment ZERO", "shape": "x"}
    assert not any("numbers not in FACTS" in p for p in check(d, "Cost: zero dollars a minute."))
    assert any("numbers not in FACTS" in p for p in check(d, "Cost: free."))


def test_non_english_lines_are_out():
    assert not hookhunt.is_english("Der war klasse! Heute stellen wir das neue Voice-Modell von ChatGPT vor.")
    assert hookhunt.is_english("What happens is the Google Assistant makes the call seamlessly in the background.")
    assert hookhunt.is_english("Okay.")   # too short to judge
