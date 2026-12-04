from vtuber import explainer as ex

SCRIPT = ("Google needed a keynote stage for that. I built mine for zero dollars a minute. Groq Whisper listens, "
          "Silero VAD waits for the pause, a Groq model decides the reply, and Groq Orpheus speaks. Pipecat stitches "
          "it in Python. Every part is free to use. Wait, most platforms charge per minute, but not this.")
VOCAB = ex._vocab(SCRIPT)
NUMS = ex.allowed_numbers(SCRIPT)


def test_off_script_versus_is_refused():
    # run 47376933674 put "Pipecat Python vs Manual Code" with a FASTER stamp on screen
    g = {"type": "versus", "left": {"label": "Pipecat", "value": "Python"},
         "right": {"label": "Manual", "value": "Code"}, "winner": "left", "stamp": "FASTER"}
    assert ex.validate(g, "", NUMS, VOCAB) is None


def test_on_script_versus_passes_and_bad_stamp_becomes_winner():
    g = {"type": "versus", "left": {"label": "Platforms", "value": "per minute"},
         "right": {"label": "Mine", "value": "$0"}, "winner": "right", "stamp": "FASTER"}
    v = ex.validate(g, "", NUMS, VOCAB)
    assert v and v["stamp"] == "WINNER"


def test_invented_price_is_refused():
    g = {"type": "versus", "left": {"label": "Them", "value": "$0.10"},
         "right": {"label": "Mine", "value": "$0"}, "winner": "right"}
    assert ex.validate(g, "", NUMS, VOCAB) is None


def test_flow_drops_unsaid_nodes_and_phone_needs_an_exchange():
    f = ex.validate({"type": "flow", "nodes": ["Whisper", "Silero", "Kubernetes", "Orpheus"]}, "", NUMS, VOCAB)
    assert f["nodes"] == ["Whisper", "Silero", "Orpheus"]
    assert ex.validate({"type": "phone", "bubbles": [["caller", "Start"]]}, "", NUMS, VOCAB) is None


def test_plan_never_repeats_a_type(monkeypatch):
    monkeypatch.setattr(ex, "validate", lambda g, *a, **k: None)   # Groq gives junk: all fallbacks
    import vtuber.groq_pool as gp
    monkeypatch.setattr(gp, "chat", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("offline")))
    out = ex.plan(["Groq Whisper listens closely", "Silero waits for pauses", "Orpheus speaks back"])
    assert all(a["type"] != b["type"] for a, b in zip(out, out[1:]))


def test_fragment_maps_to_its_own_words_not_another_sentence():
    sents = [s for s in SCRIPT.replace(". ", ".|").split("|")]
    assert ex._script_line("Seal arrow VAD waits for the", sents).startswith("Silero VAD waits")
    assert ex._script_line("Grok Whisper listens,", sents) == "Groq Whisper listens,"
