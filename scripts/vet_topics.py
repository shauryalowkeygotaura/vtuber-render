"""Would a stranger care? Run it after adding topics: python scripts/vet_topics.py [file ...]
Prints each topic's boast and "ok" or "SO WHAT". Move the latter to scripts/topics/retired/ or sharpen them."""
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from vtuber import hookwriter as hw  # noqa: E402


def one(f):
    top, _, rest = f.read_text("utf-8").partition("\n")
    try:
        ok, boast = hw.worth(top, rest.partition("CTA:")[0])
        return f"{'ok     ' if ok else 'SO WHAT'} {f.stem}: {boast}"
    except Exception as e:  # noqa: BLE001 - one failed call must not hide the others
        return f"FAILED  {f.stem}: {str(e)[:90]}"


if __name__ == "__main__":
    files = [Path(a) for a in sys.argv[1:]] or sorted((ROOT / "scripts/topics").glob("*.txt"))
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(one, files):
            print(line, flush=True)
