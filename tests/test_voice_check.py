"""talk._verified: when a take is said again. Every extra take is one more Orpheus and one more Whisper request."""
import types

import pytest

import talk

LINE = "Comment TRICK and I send the code."


def voice(heard: str):
    takes = []
    orp = types.SimpleNamespace(SR=24000, synth=lambda text, voice: takes.append(text) or b"\0\0" * int(24000 * 2.6),
                                align=lambda pcm, text: [(w, 0, 0) for w in heard.split()])
    return orp, takes


@pytest.mark.parametrize("heard", [LINE, "Comment trick and I'll send the code."])
def test_one_little_word_misheard_in_a_short_line_is_not_a_bad_take(heard):
    """Runs 65 and 69 said the closing line three times in every render, each heard 86%: six words of seven. The log does not
    say which word; "I send" heard as "I'll send" is the likely one."""
    orp, takes = voice(heard)
    talk._verified(orp, LINE, "troy")
    assert len(takes) == 1


@pytest.mark.parametrize("heard", ["Call trick and I send the code.", "Comment trick and I send the.", "Comment trick send the code."])
def test_a_wrong_big_word_or_two_lost_words_are_said_again(heard):
    orp, takes = voice(heard)
    talk._verified(orp, LINE, "troy")
    assert len(takes) == 3


def test_a_lost_not_is_always_said_again():
    orp, takes = voice("The machine does call you.")
    talk._verified(orp, "The machine does not call you.", "troy")
    assert len(takes) == 3
