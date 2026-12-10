"""Voice articles with Speechify's API, on its free monthly allowance.

Lewis (Kokoro, in tts.py) is the backup: when Speechify isn't set up, is
switched off, has run out for the month or stops working, Lewis reads instead.
Each article uses one voice from start to finish, never a mix.

This also keeps track of whether Speechify is working, so a problem (the key
refused, or the service unreachable) can be shown as a warning in the app."""
import base64
import hashlib
import json
import logging
import random
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np

from . import config, db, names, tts

log = logging.getLogger("earmark.speechify")

API = "https://api.speechify.ai"
MAX_CHARS = 1800      # per request (Speechify allows 2,000)
CONCURRENT = 3        # requests at once (the free plan allows 3)
GAP = 1.05            # seconds between requests (the free plan allows 1 a second)
FAILS_TO_ALERT = 3    # failures in a row before showing a warning
RECHECK_OK = 6 * 3600       # how often to check Speechify still works
RECHECK_PROBLEM = 3600      # ...and how often while there's a problem

# Voice id: (name shown in the app, "m" or "f"). Keep this order: an author's
# voice is picked by position, so reordering would change who reads whom.
VOICES = {
    "alec": ("Alec", "m"),
    "edmund_32": ("Edmund", "m"),
    "hugh_32": ("Hugh", "m"),
    "michael": ("Michael", "m"),
    "john-rhys-davies": ("John", "m"),
    "imogen_32": ("Imogen", "f"),
    "beatrice_32": ("Beatrice", "f"),
    "marnie": ("Marnie", "f"),
    "marian": ("Marian", "f"),
}
LEWIS = "Lewis"


class Unavailable(Exception):
    """Speechify can't voice this article, so Lewis will."""


# ---------- settings ----------

def enabled() -> bool:
    return bool(config.SPEECHIFY_API_KEY)


def lewis_only() -> bool:
    return db.get_setting("voice_mode") == "lewis"


def set_lewis_only(on: bool) -> None:
    db.put_setting("voice_mode", "lewis" if on else "auto")


def _month() -> str:
    return datetime.now().strftime("%Y-%m")


_count_lock = threading.Lock()


def used() -> int:
    """Characters used this calendar month."""
    month, _, n = db.get_setting("speechify_used").partition(":")
    return int(n) if month == _month() and n.isdigit() else 0


def _add_used(n: int) -> None:
    with _count_lock:
        db.put_setting("speechify_used", f"{_month()}:{used() + n}")


def allowance_full() -> bool:
    """Speechify said this month's allowance has run out, or we've counted that it has."""
    return db.get_setting("speechify_full") == _month() or used() >= config.SPEECHIFY_MONTHLY - MAX_CHARS


def fits(chars: int) -> bool:
    return used() + chars <= config.SPEECHIFY_MONTHLY


def usable() -> bool:
    """Should new articles be voiced by Speechify right now?"""
    return enabled() and not lewis_only() and not problem() and not allowance_full()


# ---------- problems ----------

def problem() -> dict | None:
    """The current problem with Speechify, if any: {kind, detail, since}."""
    raw = db.get_setting("speechify_problem")
    return json.loads(raw) if raw else None


def _set_problem(kind: str, detail: str) -> None:
    current = problem()
    if current and current["kind"] == kind:
        return
    log.warning("Speechify problem (%s): %s. Lewis will read articles until it's fixed.", kind, detail)
    db.put_setting("speechify_problem", json.dumps({"kind": kind, "detail": detail, "since": time.time()}))


_fails = {"n": 0}


def _failure(kind: str, detail: str) -> None:
    """One failed request. A few in a row means something's wrong."""
    _fails["n"] += 1
    log.warning("Speechify request failed (%s): %s", kind, detail)
    if _fails["n"] >= FAILS_TO_ALERT:
        _set_problem(kind, detail)


def _success() -> None:
    _fails["n"] = 0
    if problem():
        log.info("Speechify is working again")
        db.put_setting("speechify_problem", "")


def _headers() -> dict:
    return {"Authorization": f"Bearer {config.SPEECHIFY_API_KEY}"}


def _error_text(r: httpx.Response) -> str:
    try:
        err = r.json().get("error") or {}
        return f"{r.status_code} {err.get('code') or ''}: {err.get('message') or ''}".strip(": ")
    except (ValueError, AttributeError):
        return f"{r.status_code} {r.text[:120]}".strip()


def _is_allowance(r: httpx.Response) -> bool:
    if r.status_code == 402:
        return True
    text = r.text.lower()
    return any(w in text for w in ("quota", "credit", "insufficient", "payment", "character limit"))


def check() -> bool:
    """Ask Speechify whether the key still works. Costs no characters."""
    if not enabled():
        return False
    db.put_setting("speechify_checked", str(time.time()))
    try:
        r = httpx.get(f"{API}/v1/voices", headers=_headers(), params={"locale": "en-GB"}, timeout=30)
    except httpx.HTTPError as e:
        _failure("down", f"Couldn't reach Speechify ({e.__class__.__name__})")
        return False
    if r.status_code == 200:
        _success()
        return True
    if r.status_code in (401, 403):
        _set_problem("refused", _error_text(r))
    else:
        _failure("down" if r.status_code >= 500 else "error", _error_text(r))
    return False


def maybe_check() -> None:
    """Called often by the worker; checks Speechify every few hours."""
    if not enabled():
        return
    try:
        last = float(db.get_setting("speechify_checked") or 0)
    except ValueError:
        last = 0
    if time.time() - last > (RECHECK_PROBLEM if problem() else RECHECK_OK):
        check()


# ---------- choosing a voice ----------

TITLES_M = {"mr", "sir", "lord"}
TITLES_F = {"mrs", "ms", "miss", "dame", "lady"}
TITLES = TITLES_M | TITLES_F | {"dr", "prof", "professor", "rev", "revd"}


def _first_author(author: str) -> str:
    first = re.split(r",|;|&|\||/|\band\b|\bwith\b", author, flags=re.I)[0]
    return re.sub(r"^\s*by\s+", "", first, flags=re.I).strip()


def guess_gender(author: str | None) -> str | None:
    """'m', 'f' or None, from the first author's first name."""
    if not author:
        return None
    words = [w.lower() for w in re.findall(r"[^\W\d_]+", _first_author(author))]
    for w in words:
        if w in TITLES_M:
            return "m"
        if w in TITLES_F:
            return "f"
        if w in TITLES:
            continue
        if w in names.MALE:
            return "m"
        if w in names.FEMALE:
            return "f"
        return None  # only the first name counts
    return None


def choose_voice(author: str | None) -> str:
    """The same author always gets the same voice, matched to their name where
    we can guess it. Without an author, any voice."""
    ids = list(VOICES)
    if not author or not _first_author(author):
        return random.choice(ids)
    gender = guess_gender(author)
    pool = [v for v in ids if VOICES[v][1] == gender] or ids
    key = " ".join(_first_author(author).lower().split())
    return pool[int(hashlib.sha256(key.encode()).hexdigest(), 16) % len(pool)]


def label(voice_id: str | None) -> str:
    return VOICES[voice_id][0] if voice_id in VOICES else LEWIS


# ---------- voicing ----------

_gate = threading.Lock()
_next_slot = [0.0]


def _wait_turn() -> None:
    with _gate:
        now = time.monotonic()
        start = max(now, _next_slot[0])
        _next_slot[0] = start + GAP
    time.sleep(start - now)


def _speak(text: str, voice: str) -> dict:
    """One request. Returns Speechify's reply, or raises Unavailable."""
    body = {"input": text, "voice_id": voice, "model": config.SPEECHIFY_MODEL,
            "output_format": "pcm_24000", "language": "en-GB"}
    trouble = 0
    for _ in range(8):
        _wait_turn()
        try:
            r = httpx.post(f"{API}/v1/audio/speech", headers=_headers(), json=body, timeout=120)
        except httpx.HTTPError as e:
            trouble += 1
            if trouble < 3:
                time.sleep(3 * trouble)
                continue
            _failure("down", f"Couldn't reach Speechify ({e.__class__.__name__})")
            raise Unavailable("unreachable")
        if r.status_code == 200:
            reply = r.json()
            _add_used(int(reply.get("billable_characters_count") or len(text)))
            _success()
            return reply
        if r.status_code == 429:  # too many requests at once: wait our turn
            try:
                wait = float(r.headers.get("retry-after", 2))
            except ValueError:
                wait = 2
            time.sleep(min(max(wait, 1), 30))
            continue
        if _is_allowance(r):
            log.info("Speechify allowance used up for %s: %s", _month(), _error_text(r))
            db.put_setting("speechify_full", _month())
            raise Unavailable("allowance used up")
        if r.status_code in (401, 403):
            _set_problem("refused", _error_text(r))
            raise Unavailable("key refused")
        if r.status_code >= 500:
            trouble += 1
            if trouble < 3:
                time.sleep(3 * trouble)
                continue
            _failure("down", _error_text(r))
            raise Unavailable("service error")
        _failure("error", _error_text(r))
        raise Unavailable(_error_text(r))
    _failure("down", "Speechify stayed too busy to answer")
    raise Unavailable("too busy")


def _units(article: dict) -> list[tuple]:
    """(paragraph, sentence, text, pause after) for the intro and every sentence.
    Sentences too long for one request are split at spaces."""
    intro = tts.intro_line(article)
    out = [(-1, 0, intro, tts.PAUSE_PARAGRAPH)] if intro else []
    for pi, para in enumerate(article["paragraphs"]):
        for si, sentence in enumerate(para):
            pause = tts.PAUSE_SENTENCE if si < len(para) - 1 else tts.PAUSE_PARAGRAPH
            pieces, cur = [], ""
            for word in tts.spoken(sentence).split():
                if cur and len(cur) + 1 + len(word) > MAX_CHARS:
                    pieces.append(cur)
                    cur = word
                else:
                    cur = f"{cur} {word}" if cur else word
            pieces.append(cur)
            for n, piece in enumerate(pieces):
                out.append((pi, si, piece, pause if n == len(pieces) - 1 else 0.0))
    return out


def _requests(units: list[tuple]) -> list[list[tuple]]:
    """Group sentences into requests: one paragraph (or part of one) each."""
    groups, cur, size = [], [], 0
    for u in units:
        if cur and (u[0] != cur[-1][0] or u[0] < 0 or size + 1 + len(u[2]) > MAX_CHARS):
            groups.append(cur)
            cur, size = [], 0
        cur.append(u)
        size += len(u[2]) + (1 if size else 0)
    if cur:
        groups.append(cur)
    return groups


def estimate(article: dict) -> int:
    return sum(len(u[2]) for u in _units(article))


def render(article: dict, voice: str, out_path: Path, on_progress=None) -> tuple[list[dict], float]:
    """Voice the article with one Speechify voice. Returns (segments, duration)
    like tts.render, or raises Unavailable having written nothing."""
    groups = _requests(_units(article))
    total = sum(len(u[2]) for g in groups for u in g) or 1
    tmp = out_path.with_suffix(".part.mp3")
    ffmpeg = tts.encoder(article, tmp)
    clock, done = 0.0, 0
    segments: list[dict] = []

    def speak(group):
        return _speak(" ".join(u[2] for u in group), voice)

    pool = ThreadPoolExecutor(max_workers=CONCURRENT)
    try:
        for group, reply in zip(groups, pool.map(speak, groups)):
            audio = np.frombuffer(base64.b64decode(reply["audio_data"]), dtype="<i2").astype(np.float32) / 32768
            length = len(audio) / tts.SAMPLE_RATE
            words = (reply.get("speech_marks") or {}).get("chunks") or []
            offset = 0
            for i, (pi, si, text, pause) in enumerate(group):
                inside = [w for w in words if offset <= w.get("start", -1) < offset + len(text)]
                start = inside[0]["start_time"] / 1000 if inside else (segments[-1]["end"] - clock if i else 0.0)
                end = inside[-1]["end_time"] / 1000 if inside else start
                end = length if i == len(group) - 1 else min(end, length)
                seg = {"start": round(clock + start, 3), "end": round(clock + end, 3), "p": pi, "s": si}
                if segments and segments[-1]["p"] == pi and segments[-1]["s"] == si:
                    segments[-1]["end"] = seg["end"]  # second piece of a long sentence
                else:
                    segments.append(seg)
                offset += len(text) + 1
            ffmpeg.stdin.write(audio.tobytes())
            clock += length
            pause = group[-1][3]
            if pause:
                ffmpeg.stdin.write(tts.silence(pause).tobytes())
                clock += pause
            done += sum(len(u[2]) for u in group)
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
