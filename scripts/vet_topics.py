"""Would a stranger care? Run it after adding topics: python scripts/vet_topics.py [file ...]
Scores every waiting topic beside the others. Move the ones marked SO WHAT to scripts/topics/retired/ or sharpen them."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vtuber import hookwriter as hw  # noqa: E402


def gist(text):
    """The question and the answer: the facts in between are shared by many topics and hide the difference."""
    answer = re.search(r"The answer: (.*)", text)
    return text.partition("\n")[0] + (f" Answer: {answer[1]}" if answer else "")


if __name__ == "__main__":
    files = [Path(a) for a in sys.argv[1:]] or sorted((ROOT / "scripts/topics").glob("*.txt"))
    topics = {f.stem: gist(f.read_text("utf-8")) for f in files}
    got = hw.wow(topics)
    for name in sorted(topics, key=lambda n: got.get(n, (-1, ""))[0]):
        n, why = got.get(name, (-1, "no score came back"))
        print(f"{'SO WHAT' if 0 <= n < hw.WOW else '       '} {n:2} {name}: {why}")
