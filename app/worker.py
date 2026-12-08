"""Background queue: one article at a time, so a small server isn't swamped.

A helper computer (see scripts/helper.py) can take waiting articles and voice
them faster. While it's checking in, the server leaves the queue to it, and
voices articles itself whenever the helper goes quiet."""
import collections
import logging
import secrets
import threading
import time
import traceback

from . import config, db, extract, tts

log = logging.getLogger("earmark.worker")

HELPER_ONLINE = 30    # seconds since the helper last checked in that count as "connected"
HELPER_TIMEOUT = 180  # seconds without news before the server takes an article back

_lock = threading.Lock()
_waiting: "collections.deque[str]" = collections.deque()
_wake = threading.Event()
_current: dict = {"id": None}
_helper: dict = {"seen": 0.0, "job": None, "skip": set()}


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
    with _lock:
        for article_id in list(_waiting):
            if article_id in _helper["skip"]:
                continue  # the helper couldn't do this one, so the server will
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
    if _helper["job"] == article_id:
        _helper["job"] = None


def helper_release(article_id: str) -> None:
    """Take an article back from the helper and voice it on the server."""
    db.update(article_id, status="queued", progress=0, helper_token=None, helper_at=None)
    _helper["skip"].add(article_id)
    helper_finished(article_id)
    enqueue(article_id, front=True)


def _reclaim_stale() -> None:
    for article_id in db.stale_helper_ids(time.time() - HELPER_TIMEOUT):
        log.info("helper went quiet on %s, voicing it here instead", article_id)
        helper_release(article_id)


def _next_for_server() -> str | None:
    online = helper_online()
    with _lock:
        for article_id in list(_waiting):
            if not online or article_id in _helper["skip"]:
                _waiting.remove(article_id)
                return article_id
    return None


# ---------- voicing on the server ----------

def process(article_id: str) -> None:
    article = db.get(article_id)
    if not article:
        return
    db.update(article_id, status="processing", progress=0, error=None, helper_token=None, helper_at=None)
    try:
        html = extract.fetch(article["url"])
        info = extract.extract(html, article["url"])
        keywords = extract.suggest_keywords(info["title"], info["paragraphs"])
        db.update(article_id, keywords=keywords, **info)
        article = db.get(article_id)

        last = {"p": 0.0}

        def progress(p: float):
            if p - last["p"] >= 0.02:  # don't hammer the database
                if db.get(article_id) is None:
                    raise Cancelled()
                last["p"] = p
                db.update(article_id, progress=round(p, 3))

        segments, duration = tts.render(article, config.AUDIO_DIR / f"{article_id}.mp3", progress)
        db.update(article_id, segments=segments, duration=duration, status="ready", progress=1)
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
            _helper["skip"].discard(article_id)


def start() -> None:
    threading.Thread(target=_run, name="earmark-worker", daemon=True).start()
    for article_id in db.pending_ids():  # resume anything interrupted by a restart
        enqueue(article_id)
