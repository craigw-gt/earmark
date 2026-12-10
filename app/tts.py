"""Turn article text into an MP3 plus per-sentence timings, using Kokoro."""
import re
import unicodedata
import os
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from . import config

SAMPLE_RATE = 24000
PAUSE_SENTENCE = 0.25  # seconds of silence between sentences
PAUSE_PARAGRAPH = 0.6  # ...and between paragraphs

# Sentences are voiced in parallel, one per CPU core (up to 4). Kokoro gains
# almost nothing from extra cores on a single short sentence, but two sentences
# at once on two cores roughly halves the total time.
def _cores() -> int:
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:  # not Linux
        return os.cpu_count() or 1


THREADS = max(1, min(int(os.environ.get("TTS_THREADS", 0)) or _cores(), 4))

_kokoro = None
_lock = threading.Lock()
_phoneme_lock = threading.Lock()  # espeak (used to phonemise) isn't guaranteed thread-safe


def engine():
    """Load the model once, on first use (it takes ~1GB of RAM)."""
    global _kokoro
    with _lock:
        if _kokoro is None:
            from kokoro_onnx import Kokoro

            _kokoro = Kokoro(str(config.MODEL_FILE), str(config.VOICES_FILE))
        return _kokoro


def spoken(text: str) -> str:
    """The words to say aloud: without emoji, arrows and other symbols, which
    voices either read out ("backhand index pointing down") or stumble over."""
    text = "".join(c for c in text if not (unicodedata.category(c) in ("So", "Sk", "Cs", "Co")
                                            or c in "\u200d\ufe0f\ufe0e"
                                            or 0x2190 <= ord(c) <= 0x21FF or 0x27F0 <= ord(c) <= 0x27FF
                                            or 0x2900 <= ord(c) <= 0x297F or 0x2B00 <= ord(c) <= 0x2BFF))
    return re.sub(r"\s+", " ", text).strip() or "."


def _speak(text: str) -> np.ndarray:
    text = spoken(text)
    eng = engine()
    with _phoneme_lock:
        phonemes = eng.tokenizer.phonemize(text, config.VOICE_LANG)
    samples, rate = eng.create(phonemes, voice=config.VOICE, speed=1.0, lang=config.VOICE_LANG, is_phonemes=True)
    if rate != SAMPLE_RATE:
        raise RuntimeError(f"Unexpected sample rate {rate}")
    return samples.astype(np.float32)


def _silence(seconds: float) -> np.ndarray:
    return np.zeros(int(SAMPLE_RATE * seconds), dtype=np.float32)


def silence(seconds: float) -> np.ndarray:
    return _silence(seconds)


def encoder(article: dict, path: Path) -> subprocess.Popen:
    """ffmpeg, waiting for 24kHz mono float PCM on stdin, writing an MP3."""
    return subprocess.Popen(
        [
            config.FFMPEG, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "f32le", "-ar", str(SAMPLE_RATE), "-ac", "1", "-i", "pipe:0",
            "-codec:a", "libmp3lame", "-b:a", config.MP3_BITRATE, "-ac", "1",
            "-id3v2_version", "3",
            "-metadata", f"title={article['title']}",
            "-metadata", f"artist={article.get('site') or ''}",
            str(path),
        ],
        stdin=subprocess.PIPE,
    )


def intro_line(article: dict) -> str:
    parts = [article["title"].rstrip(".") + "."]
    if article.get("source") == "text":
        # Pasted in: there's no site or author to name, and when the title is
        # the opening sentence itself, saying it first would say it twice.
        norm = lambda t: re.sub(r"\W+", " ", spoken(t)).strip().lower()
        first = (article.get("paragraphs") or [[""]])[0][0] if article.get("paragraphs") else ""
        return "" if first and norm(first).startswith(norm(article["title"])) else parts[0]
    if article.get("author") and article.get("site"):
        parts.append(f"By {article['author']}, for {article['site']}.")
    elif article.get("site"):
        parts.append(f"From {article['site']}.")
    return " ".join(parts)


def render(article: dict, out_path: Path, on_progress=None) -> tuple[list[dict], float]:
    """Speak the intro and every sentence. Streams PCM into ffmpeg so memory
    stays flat however long the article is. Returns (segments, duration)."""
    paragraphs = article["paragraphs"]
    total = sum(len(p) for p in paragraphs) + 1
    tmp = out_path.with_suffix(".part.mp3")

    ffmpeg = encoder(article, tmp)

    segments: list[dict] = []
    clock = 0.0
    done = 0

    def write(audio: np.ndarray):
        nonlocal clock
        ffmpeg.stdin.write(audio.tobytes())
        clock += len(audio) / SAMPLE_RATE

    # (paragraph, sentence, text, pause after). p = -1 marks the spoken intro.
    intro = intro_line(article)
    jobs = [(-1, 0, intro, PAUSE_PARAGRAPH)] if intro else []
    for pi, para in enumerate(paragraphs):
        for si, sentence in enumerate(para):
            jobs.append((pi, si, sentence, PAUSE_SENTENCE if si < len(para) - 1 else PAUSE_PARAGRAPH))

    pool = ThreadPoolExecutor(max_workers=THREADS)
    try:
        # map() voices sentences in parallel but hands them back in order
        for (pi, si, _text, pause), audio in zip(jobs, pool.map(_speak, (j[2] for j in jobs))):
            start = clock
            write(audio)
            segments.append({"start": round(start, 3), "end": round(clock, 3), "p": pi, "s": si})
            write(_silence(pause))
            done += 1
            if on_progress:
                on_progress(done / total)
        ffmpeg.stdin.close()
        if ffmpeg.wait() != 0:
            raise RuntimeError("ffmpeg failed to encode the audio")
    except BaseException:
        pool.shutdown(wait=False, cancel_futures=True)
        ffmpeg.kill()
        tmp.unlink(missing_ok=True)
        raise

    pool.shutdown(wait=False)
    tmp.replace(out_path)
    return segments, round(clock, 3)


def _ts(seconds: float) -> str:
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h):02d}:{int(m):02d}:{s:06.3f}"


def vtt(article: dict) -> str:
    """WebVTT transcript, one cue per sentence, for podcast apps."""
    lines = ["WEBVTT", ""]
    intro = intro_line(article)
    for n, seg in enumerate(article["segments"], 1):
        text = intro if seg["p"] < 0 else article["paragraphs"][seg["p"]][seg["s"]]
        lines += [str(n), f"{_ts(seg['start'])} --> {_ts(seg['end'])}", text.replace("-->", "->"), ""]
    return "\n".join(lines)
