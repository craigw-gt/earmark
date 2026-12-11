"""Background queue: one article at a time, so a small server isn't swamped.

When Speechify is working (see speechify.py), the server voices every article
with it, since that's quick for the server. Otherwise Lewis (Kokoro) reads.

A helper computer (see scripts/helper.py) can take Lewis's work and do it
faster. While it's checking in, the server leaves those articles to it, and
voices them itself whenever the helper goes quiet."""
import collections
import logging
import secrets
import threading
import time
import traceback

from . import config, db, extract, speechify, tags, tts

log = logging.getLogger("earmark.worker")

HELPER_ONLINE = 30    # seconds since the helper last checked in that count as "connected"
HELPER_TIMEOUT = 180  # seconds without news before the server takes an article back

_lock = threading.Lock()
_waiting: "collections.deque[str]" = collections.deque()
_wake = threading.Event()
_current: dict = {"id": None}
_helper: dict = {"seen": 0.0, "job": None, "skip": set()}
_lewis: set[str] = set()  # articles Speechify couldn't take, waiting for Lewis
_engine: dict[str, str] = {}  # article id: which engine the server is voicing it with


class Cancelled(Exception):
    """The article was deleted while its audio was being made."""


def enqueue(article_id: str, front: bool = False) -> None:
    with _lock:
        if article_id in _waiting:
            return
        if front:
            _waiting.appendleft(article_id)
        else:
            _waiting.append(article_id)
    _wake.set()


def engine_of(article: dict) -> str | None:
    """Who's voicing an article right now ("Speechify" or "Lewis"), or None if nobody is."""
    if article.get("status") != "processing":
        return None
    if article.get("helper_token"):
        return "Lewis"
    return _engine.get(article["id"])


def ahead_of(article_id: str) -> int | None:
    """How many articles will be voiced before this one, or None if it isn't waiting."""
    with _lock:
        waiting = list(_waiting)
    if article_id not in waiting:
        return None
    busy = (1 if _current["id"] else 0) + (1 if _helper["job"] else 0)
    return waiting.index(article_id) + busy


# ---------- helper computer ----------

def helper_seen() -> None:
    _helper["seen"] = time.time()


def helper_online() -> bool:
    return bool(config.HELPER_KEY) and time.time() - _helper["seen"] < HELPER_ONLINE


def helper_claim() -> dict | None:
    """Hand the next waiting article to the helper, or None if there isn't one."""
    speechify_on = speechify.usable()
    with _lock:
        for article_id in list(_waiting):
            if article_id in _helper["skip"]:
                continue  # the helper couldn't do this one, so the server will
            if speechify_on and not _wants_lewis(article_id):
                continue  # the server will voice this one with Speechify
            if _is_text(article_id) or _is_revoice(article_id):
                continue  # pasted text or a re-voice: the server voices it (there's no page for the helper to fetch)
            _waiting.remove(article_id)
            article = db.get(article_id)
            if not article or article["status"] == "ready":
                continue
            token = secrets.token_urlsafe(16)
            db.update(article_id, status="processing", progress=0, error=None,
                      helper_token=token, helper_at=time.time())
            _helper["job"] = article_id
            log.info("helper took %s", article_id)
            return {"id": article_id, "token": token, "url": article["url"]}
    return None


def helper_finished(article_id: str) -> None:
    _lewis.discard(article_id)
    if _helper["job"] == article_id:
        _helper["job"] = None


def helper_release(article_id: str) -> None:
    """Take an article back from the helper and voice it on the server."""
    db.update(article_id, status="queued", progress=0, helper_token=None, helper_at=None)
    _helper["skip"].add(article_id)
    if _helper["job"] == article_id:
        _helper["job"] = None
    enqueue(article_id, front=True)


def _reclaim_stale() -> None:
    for article_id in db.stale_helper_ids(time.time() - HELPER_TIMEOUT):
        log.info("helper went quiet on %s, voicing it here instead", article_id)
        helper_release(article_id)


def _next_for_server() -> str | None:
    online = helper_online()
    speechify_on = speechify.usable()
    with _lock:
        for article_id in list(_waiting):
            if ((speechify_on and not _wants_lewis(article_id)) or not online or article_id in _helper["skip"]
                    or _is_text(article_id) or _is_revoice(article_id)):
                _waiting.remove(article_id)
                return article_id
    return None


# ---------- voicing on the server ----------

def _is_text(article_id: str) -> bool:
    a = db.get(article_id)
    return bool(a and a.get("source") == "text")


def _is_revoice(article_id: str) -> bool:
    """Voiced before and being voiced again: it keeps its text, title and
    notes, so it's never fetched again and never handed to the helper."""
    a = db.get(article_id)
    return bool(a and a.get("segments"))


def revoice(article_id: str) -> None:
    """Make an article's audio again (the refresh icon on its card). The new
    recording replaces the old one when it's finished."""
    db.update(article_id, status="queued", progress=0, error=None, voice_pref=None)
    enqueue(article_id, front=True)


def _retimer(old: list[dict], new: list[dict], old_len: float, new_len: float):
    """Map a time in the old recording to the same place in the new one,
    sentence by sentence, so notes and your place stay where they were."""
    spans = {(g["p"], g["s"]): (g["start"], g["end"]) for g in new}

    def move(t: float) -> float:
        if t is None:
            return t
        if old_len and t >= old_len - 10:
            return new_len  # finished stays finished
        here = None
        for g in old:
            if g["start"] <= t:
                here = g
            else:
                break
        if here and (here["p"], here["s"]) in spans:
            a, b = spans[(here["p"], here["s"])]
            width = max(here["end"] - here["start"], 0.001)
            share = min(max((t - here["start"]) / width, 0.0), 1.0)
            return round(a + share * (b - a), 2)
        return round(t * new_len / old_len, 2) if old_len else 0.0
    return move


def _swap_in(article_id: str, old: dict, segments: list[dict], duration: float, voice) -> None:
    """Store a finished recording. For a re-voice, carry notes and the
    listening place across to the new timings."""
    fields = dict(segments=segments, duration=duration, status="ready", progress=1, voice=voice)
    if old.get("segments"):
        move = _retimer(old["segments"], segments, old.get("duration") or 0, duration)
        if old.get("position") is not None:
            fields["position"] = move(old["position"])
        db.retime_notes(article_id, move)
    db.update(article_id, **fields)


def _wants_lewis(article_id: str) -> bool:
    """Lewis reads this one: Speechify couldn't, or the owner chose Lewis when adding it."""
    if article_id in _lewis:
        return True
    a = db.get(article_id)
    return bool(a and a.get("voice_pref") == "lewis")


def _for_lewis(article_id: str) -> bool:
    """Speechify can't take this one. If the helper's there, hand it over
    (it's faster) and return True; otherwise the server reads it with Lewis."""
    if not helper_online() or article_id in _helper["skip"] or _is_text(article_id) or _is_revoice(article_id):
        return False
    _lewis.add(article_id)
    db.update(article_id, status="queued", progress=0)
    enqueue(article_id, front=True)
    return True


def process(article_id: str) -> None:
    article = db.get(article_id)
    if not article:
        return
    use_speechify = not _wants_lewis(article_id) and speechify.usable()
    _engine[article_id] = "Speechify" if use_speechify else "Lewis"
    db.update(article_id, status="processing", progress=0, error=None, helper_token=None, helper_at=None)
    old = article
    try:
        if article.get("segments"):
            info = {"title": article["title"]}  # a re-voice: the text is already here
        elif article.get("source") == "text":
            # Pasted in: nothing to fetch. Make a title from the text first,
            # since the audio opens by reading it.
            info = {"title": tags.make_title(article) or article["title"]}
            db.update(article_id, **info)
        else:
            html = extract.fetch(article["url"])
            info = extract.extract(html, article["url"])
            db.update(article_id, **info)
        if not old.get("segments"):
            tags.tag_later(article_id)  # picked in the background, so voicing isn't held up
        article = db.get(article_id)

        last = {"p": 0.0}

        def progress(p: float):
            if p - last["p"] >= 0.02:  # don't hammer the database
                if db.get(article_id) is None:
                    raise Cancelled()
                last["p"] = p
                db.update(article_id, progress=round(p, 3))

        out = config.AUDIO_DIR / f"{article_id}.mp3"
        if use_speechify and speechify.usable():
            voice = speechify.choose_voice(article["author"])
            if speechify.fits(speechify.estimate(article)):
                try:
                    segments, duration = speechify.render(article, voice, out, progress)
                    _swap_in(article_id, old, segments, duration, voice)
                    log.info("ready: %s (%.0fs audio, %s)", info["title"], duration, speechify.label(voice))
                    return
                except speechify.Unavailable as e:
                    log.info("Speechify couldn't voice %s (%s), Lewis will", article_id, e)
                    db.update(article_id, progress=0)
                    last["p"] = 0.0
            _engine[article_id] = "Lewis"
            if _for_lewis(article_id):
                return
        _engine[article_id] = "Lewis"
        segments, duration = tts.render(article, out, progress)
        _swap_in(article_id, old, segments, duration, None)
        log.info("ready: %s (%.0fs audio)", info["title"], duration)
    except Cancelled:
        (config.AUDIO_DIR / f"{article_id}.mp3").unlink(missing_ok=True)
        log.info("cancelled %s (deleted while processing)", article_id)
    except extract.ExtractError as e:
        db.update(article_id, status="failed", error=str(e))
    except Exception as e:  # keep the worker alive whatever happens
        log.error("failed %s\n%s", article_id, traceback.format_exc())
        db.update(article_id, status="failed", error=f"Something went wrong: {e.__class__.__name__}")


def _run() -> None:
    while True:
        try:
            _reclaim_stale()
        except Exception:
            log.error("reclaim failed\n%s", traceback.format_exc())
        try:
            speechify.maybe_check()
        except Exception:
            log.error("Speechify check failed\n%s", traceback.format_exc())
        article_id = _next_for_server()
        if not article_id:
            _wake.wait(2)
            _wake.clear()
            continue
        _current["id"] = article_id
        try:
            process(article_id)
        finally:
            _current["id"] = None
            _engine.pop(article_id, None)
            if article_id not in _waiting:  # not handed on to the helper
                _helper["skip"].discard(article_id)
                _lewis.discard(article_id)


def start() -> None:
    threading.Thread(target=_run, name="earmark-worker", daemon=True).start()
    for article_id in db.pending_ids():  # resume anything interrupted by a restart
        enqueue(article_id)
