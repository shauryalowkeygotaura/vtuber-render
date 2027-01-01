"""The picture for every sentence of the handwritten reels, chosen by hand: python scripts/pick_pictures.py writes
assets/scenes/pictures.json ({sentence: world}), which vtuber/scenes.py uses before it asks the model.
Guessing by keyword put a coin monster on "he calls his dentist" (2026-12-27). `world*3` = the next three sentences.
The second sentence is always the locked vault, the last two are the open vault and the comment bubble."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vtuber import hookwriter as hw, scenes  # noqa: E402

PICKS = {
    "01": "both_talk | coin_monster*2 keypad_maze riso_shout*4 ink_ear rain_call",
    "02": "mood_wave | fox_mask*2 flat_birds same_words ink_ear*4 line_mind let_go",
    "03": "robot_team | cash_tower self_pen iso_gate stamp_reject last_light",
    "04": "fox_mask | stamp_reject*3 self_pen*2 game_crash",
    "05": "flat_birds | keypad_maze*4 riso_shout ink_ear*3 rain_call",
    "07": "vox | coin_monster cash_tower sand_clock felt_stitch robot_team*2 night_desk",
    "09": "fox_mask | iso_gate same_words*2 ink_ear mood_wave let_go",
    "10": "mood_wave | flat_birds robot_team same_words*2 ink_ear rain_call",
    "11": "night_desk | tape_charm*5 coin_monster ink_ear let_go",
    "12": "ink_ear | flat_birds*2 pause*2 sand_clock*2 both_talk rain_call",
    "14": "night_desk | brain_five*2 pause self_pen line_mind riso_shout robot_team rain_call",
    "17": "fox_mask | riso_shout cash_tower same_words stamp_reject let_go",
    "22": "line_mind | empty_seats*3 stamp_reject iso_gate robot_team last_light",
    "26": "robot_team | self_pen*2 brain_five*2 stamp_reject*2 game_crash",
    "28": "robot_team | night_desk*3 iso_gate night_desk*2 paper_calendar rain_call",
    "30": "sand_clock | train_gone*2 riso_shout ink_ear self_pen mood_wave train_gone",
    "31": "let_go | same_words felt_stitch mood_wave*4 riso_shout*3 last_light",
    "32": "robot_team | sand_clock*4 empty_seats self_pen felt_stitch let_go",
    "33": "fox_mask | night_desk mood_wave stamp_reject ink_ear*3 last_light",
    "34": "ink_ear | night_desk riso_shout cash_tower fox_mask*2 tape_charm rain_call",
    "35": "fox_mask | self_pen fox_mask riso_shout tape_charm ink_ear rain_call",
    "36": "iso_gate | keypad_maze riso_shout stamp_reject robot_team line_mind*3 last_light",
    "37": "ink_ear | night_desk iso_gate fox_mask line_mind riso_shout last_light",
    "38": "line_mind | same_words ink_ear brain_five*2 self_pen let_go",
    "39": "brain_five | iso_gate fox_mask*2 stamp_reject robot_team last_light",
}


def pictures():
    out = {}
    for f in sorted((ROOT / "scripts/topics").glob("*.txt")):
        script = f.read_text("utf-8").partition("SCRIPT:")[2]
        if f.name[:2] not in PICKS or not script:
            continue
        first, _, rest = PICKS[f.name[:2]].partition(" | ")
        names = [first, "vault_blueprint"]
        for word in rest.split():
            name, _, n = word.partition("*")
            names += [name] * int(n or 1)
        names += ["vault_open", "comment"]
        lines = hw._sentences(script)
        if len(lines) != len(names):
            sys.exit(f"{f.name}: {len(lines)} sentences, {len(names)} pictures\n" + "\n".join(
                f"  {n or '?':16} {x}" for n, x in zip(names + [""] * 9, lines)))
        seen = {}
        for x, n in zip(lines, names):
            if seen.setdefault(scenes.key(x), n) != n:
                sys.exit(f"{f.name}: the same sentence has two pictures: {x}")
            out[scenes.key(x)] = n
    return out


if __name__ == "__main__":
    got = pictures()
    (ROOT / "assets/scenes/pictures.json").write_text(json.dumps(got, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(len(got), "sentences have a picture")
