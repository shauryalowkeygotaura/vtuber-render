"""stitch.py -- a trending clip as the hook, the avatar's twist as the payoff.

@robertmckeaveney's stitch shape: open on a clip people already recognise
(the familiar claim), hard-cut to your reaction that flips it. Recognition
does the hook's job in the first second; the twist is what's new.

    fetch(url)        yt-dlp download (any site yt-dlp supports; https only)
    hook_window(clip) where to cut: end of the clip's first sentence, 1.5-6 s
    ref_text(clip)    what the clip says in that window -> hookwriter --ref
    prepend(...)      clip window + the rendered reel -> one 1080x1920 mp4

Fails loud: a stitch reel without its clip is a different reel, so errors
raise instead of silently rendering the twist alone.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

W, H, FPS = 1080, 1920, 30
MIN_S, MAX_S = 1.5, 6.0
# A clip this short or shorter arrives already cut on a whole sentence (hookhunt allows 7 s lines + padding)
# and is played WHOLE. It was MAX_S + 0.5: run 47346367534 re-cut a 7.2 s Duplex line at 3.2 s, mid-sentence.
TRIMMED_MAX = 8.0
FADE = 0.06   # s of audio fade either side of the cut: a hard video cut, no click
URL = re.compile(r"^https://[A-Za-z0-9.-]+\.[A-Za-z]{2,}(/[A-Za-z0-9._~/?=&%+:@-]*)?$")


def is_url(s: str) -> bool:
    return bool(URL.match(s or ""))


def fetch(url: str, dest_dir: Path, seconds: float = MAX_S + 4) -> Path:
    """Download one clip (<= 1080p, mp4) with yt-dlp. Whitelisted https URL only."""
    if not is_url(url):
        raise ValueError(f"stitch: not an https URL: {url[:80]!r}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    # yt-dlp skips a download whose output already exists, so a leftover stitch.mp4 from an
    # earlier clip would be silently reused (2026-12-04: re-stitched the rejected AI ad). Clear it.
    for old in dest_dir.glob("stitch.*"):
        old.unlink()
    exe = shutil.which("yt-dlp")
    cmd = [exe] if exe else [sys.executable, "-m", "yt_dlp"]
    out = dest_dir / "stitch.%(ext)s"
    # only the opening is ever used: fetch the first MAX_S + 4 s, not an 8-minute video
    r = subprocess.run(cmd + ["--no-playlist", "-q", "--no-warnings",
                              "-f", "bv*[height<=1920][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=1920]+ba/b",
                              "--download-sections", f"*0-{seconds:g}", "--force-keyframes-at-cuts",
                              "--merge-output-format", "mp4", "-o", str(out), "--", url],
                       capture_output=True, text=True, timeout=300)
    got = sorted(dest_dir.glob("stitch.*"))
    if r.returncode != 0 or not got:
        # ffmpeg asking for a part of the video gets "403 forbidden" on about half of them (exit 3436169992,
        # 2026-12-27). yt-dlp's own downloader does not: take a small whole copy instead.
        for old in got:
            old.unlink()
        r = subprocess.run(cmd + ["--no-playlist", "-q", "--no-warnings", "--max-filesize", "150M",
                                  "-f", "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/b[height<=720]",
                                  "--merge-output-format", "mp4", "-o", str(out), "--", url],
                           capture_output=True, text=True, timeout=300)
        got = sorted(dest_dir.glob("stitch.mp4"))
    if r.returncode != 0 or not got:
        raise RuntimeError(f"stitch: download failed: {(r.stderr or r.stdout)[-300:]}")
    return got[0]


def _probe(clip: Path) -> tuple[float, bool]:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type",
                        "-of", "json", str(clip)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"stitch: cannot read {clip.name}: {r.stderr[-200:]}")
    d = json.loads(r.stdout)
    dur = float(d.get("format", {}).get("duration") or 0)
    return dur, any(s.get("codec_type") == "audio" for s in d.get("streams", []))


def pick_window(segments: list[dict], duration: float, lo: float = MIN_S, hi: float = MAX_S) -> float:
    """Cut after the first sentence that ends inside [lo, hi]; else at hi (or the clip's end).
    A sentence end keeps the claim whole: cutting mid-word reads as a mistake, not a stitch."""
    hi = min(hi, duration) if duration > 0 else hi
    for s in segments:
        end = float(s.get("end", 0))
        if lo <= end <= hi and str(s.get("text", "")).rstrip().endswith((".", "!", "?")):
            return round(end + 0.15, 2)   # a breath after the last word
    for s in segments:   # no punctuation: the first segment end in range
        end = float(s.get("end", 0))
        if lo <= end <= hi:
            return round(end + 0.15, 2)
    return round(hi, 2)


def _audio_only(clip: Path, seconds: float, out: Path) -> Path:
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-t", f"{seconds + 2:.2f}", "-vn",
                        "-ac", "1", "-ar", "16000", str(out)], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"stitch: audio extract failed: {r.stderr[-200:]}")
    return out


def analyse(clip: Path, work: Path) -> tuple[float, str]:
    """(cut point in seconds, what is said before it). Whisper via Groq; no key -> fixed 4 s, no text."""
    dur, has_audio = _probe(clip)
    if not has_audio:
        return min(4.0, dur or 4.0), ""
    try:
        from vtuber import performance  # noqa: PLC0415
        segs = performance.transcribe(str(_audio_only(clip, MAX_S, work / "stitch.wav")))
    except Exception as e:  # noqa: BLE001 -- Groq down: a fixed cut still makes the reel
        print(f"  stitch: transcribe failed ({e}); cutting at 4 s", file=sys.stderr)
        return min(4.0, dur or 4.0), ""
    cut = pick_window(segs, dur)
    text = " ".join(s["text"].strip() for s in segs if float(s.get("start", 0)) < cut).strip()
    return cut, text


FONT = Path(__file__).resolve().parents[1] / "assets" / "fonts" / "ArchivoBlack-Regular.ttf"
LABEL_OK = re.compile(r"[^A-Za-z0-9 @._&'-]")


def clean_label(text: str) -> str:
    """Whitelist for the on-clip name: letters, digits, space and @._&'- only, 40 chars."""
    return re.sub(r"\s+", " ", LABEL_OK.sub("", text or "")).strip()[:40]


def _label_filter(label: str, work: Path) -> str:
    """drawtext reading the name from a file (never inlined into the filter graph)."""
    txt = work / "label.txt"
    txt.write_text(label, encoding="utf-8")
    esc = lambda p: p.resolve().as_posix().replace(":", r"\:")  # noqa: E731 -- ffmpeg path escaping
    return (f",drawtext=fontfile='{esc(FONT)}':textfile='{esc(txt)}':fontsize=46:fontcolor=white:"
            f"box=1:boxcolor=black@0.6:boxborderw=18:x=(w-text_w)/2:y=h*0.11")


# A stitched clip keeps its WHOLE frame: sharp in the middle, a blurred zoom of itself fills the rest.
# Cover-cropping 16:9 to 9:16 keeps only the middle third: the 12-03 Musk clip showed the empty floor
# between two people, and the Google Duplex slide would lose its text. Works for any aspect.
FIT = (f"split[fit_a][fit_b];"
       f"[fit_a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=28:2,eq=brightness=-0.12[fit_bg];"
       f"[fit_b]scale={W}:{H}:force_original_aspect_ratio=decrease[fit_fg];"
       f"[fit_bg][fit_fg]overlay=(W-w)/2:(H-h)/2,fps={FPS},setsar=1,format=yuv420p")


def prepend(clip: Path, seconds: float, reel: Path, out: Path, label: str = "") -> Path:
    """[clip 0..seconds, fitted into 1080x1920 (FIT)] + [reel] -> out. Hard cut, no transition:
    the snap from their clip to your face IS the twist landing. `label` (who is speaking) sits on the
    clip so the viewer knows a real, named person said it."""
    _, has_audio = _probe(clip)
    reel_dur, reel_audio = _probe(reel)
    cover = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
             f"fps={FPS},setsar=1,format=yuv420p")
    label = clean_label(label)
    cover0 = FIT + (_label_filter(label, out.parent) if label and FONT.exists() else "")
    norm = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    a0 = (f"[0:a]atrim=0:{seconds},asetpts=PTS-STARTPTS,{norm},"
          f"afade=t=out:st={max(0.0, seconds - FADE):.3f}:d={FADE}[a0]" if has_audio
          else f"anullsrc=r=48000:cl=stereo,atrim=0:{seconds},{norm}[a0]")
    a1 = f"[1:a]{norm},afade=t=in:d={FADE / 2}[a1]" if reel_audio else f"anullsrc=r=48000:cl=stereo,atrim=0:{reel_dur:.3f},{norm}[a1]"
    graph = (f"[0:v]trim=0:{seconds},setpts=PTS-STARTPTS,{cover0}[v0];{a0};"
             f"[1:v]setpts=PTS-STARTPTS,{cover}[v1];{a1};[v0][a0][v1][a1]concat=n=2:v=1:a=1[v][a]")
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(clip), "-i", str(reel), "-filter_complex", graph,
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)],
                       capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(f"stitch: join failed: {r.stderr[-400:]}")
    return out


CLIP_REPO = "shauryalowkeygotaura/vtuber-render-memes"   # PRIVATE; CI already clones it (MEMES_DEPLOY_KEY)
CLIP_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}\.mp4$")


def trim(clip: Path, seconds: float, out: Path, start: float = 0.0, label: str = "") -> Path:
    """Just the hook window, re-encoded small, already 1080x1920 with the speaker's name burned in:
    what travels to CI instead of a URL CI can't open (and CI never has to know the name)."""
    vf = (FIT + (_label_filter(clean_label(label), out.parent) if clean_label(label) and FONT.exists() else ""))
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.2f}", "-i", str(clip), "-t", f"{seconds:.2f}",
                        "-vf", vf, "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-c:a", "aac", "-b:a", "160k",
                        "-movflags", "+faststart", str(out)], capture_output=True, text=True)
    if r.returncode != 0 or not out.exists():
        raise RuntimeError(f"stitch: trim failed: {r.stderr[-200:]}")
    return out


def upload(clip: Path, name: str) -> str:
    """Put a trimmed clip in the private clip repo at stitch/<name> via the GitHub API (gh auth).
    YouTube/IG refuse GitHub's runners, so the download happens here and CI reads this copy.
    Returns the sidecar value 'clip:<name>'."""
    import base64  # noqa: PLC0415
    import tempfile  # noqa: PLC0415
    if not CLIP_NAME.match(name):
        raise ValueError(f"stitch: bad clip name {name!r}")
    import os  # noqa: PLC0415
    path = f"repos/{CLIP_REPO}/contents/stitch/{name}"
    # gh's keyring lookup is flaky from a child process on Windows (401 "Bad credentials"); resolve the
    # token once and hand it over explicitly. Never printed.
    tok = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
    env = dict(os.environ, GH_TOKEN=tok) if tok else None
    sha = subprocess.run(["gh", "api", path, "-q", ".sha"], capture_output=True, text=True, env=env).stdout.strip()
    body = {"message": f"stitch clip {name}", "content": base64.b64encode(clip.read_bytes()).decode()}
    if re.fullmatch(r"[0-9a-f]{40}", sha):
        body["sha"] = sha   # replacing an existing clip of the same name
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump(body, fh)
    try:
        r = subprocess.run(["gh", "api", "-X", "PUT", path, "--input", fh.name, "-q", ".content.path"],
                           capture_output=True, text=True, timeout=180, env=env)
    finally:
        Path(fh.name).unlink(missing_ok=True)
    if r.returncode != 0:
        raise RuntimeError(f"stitch: upload failed: {r.stderr[-300:]}")
    return f"clip:{name}"


def main() -> int:
    import argparse  # noqa: PLC0415
    ap = argparse.ArgumentParser(description="download a clip and show its hook window + transcript")
    ap.add_argument("src", help="https URL or a local video")
    a = ap.parse_args()
    work = Path("output") / ".stitch"
    work.mkdir(parents=True, exist_ok=True)
    clip = fetch(a.src, work) if is_url(a.src) else Path(a.src)
    cut, text = analyse(clip, work)
    print(json.dumps({"clip": str(clip), "cut": cut, "says": text}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
