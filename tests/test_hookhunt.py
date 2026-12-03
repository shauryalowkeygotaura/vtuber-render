from vtuber import hookhunt, hookwriter


def test_candidate_lines_are_whole_sentences_anywhere_in_the_horizon():
    segs = [{"start": 0, "end": 1.0, "text": "My name is Alex."},              # too short
            {"start": 12.0, "end": 15.5, "text": "AI will replace every receptionist."},
            {"start": 15.5, "end": 25.0, "text": "And here is a very long rambling sentence."},  # too long
            {"start": 50.0, "end": 53.0, "text": "Past the horizon."}]
    lines = hookhunt.candidate_lines(segs)
    assert (11.9, 15.65, "AI will replace every receptionist.") in lines
    assert all(t != "Past the horizon." for _, _, t in lines)
    assert all(1.5 <= e - s - 0.25 <= hookhunt.MAX_LINE for s, e, _ in lines)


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
