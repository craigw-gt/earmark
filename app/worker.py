"""Background queue: one article at a time, so a small server isn't swamped."""
import logging
import queue
import threading
import traceback

from . import config, db, extract, tts

log = logging.getLogger("earmark.worker")
_jobs: "queue.Queue[str]" = queue.Queue()


class Cancelled(Exception):
    """The article was deleted while its audio was being made."""


def enqueue(article_id: str) -> None:
    _jobs.put(article_id)


def process(article_id: str) -> None:
    article = db.get(article_id)
    if not article:
        return
    db.update(article_id, status="processing", progress=0, error=None)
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
        article_id = _jobs.get()
        process(article_id)
        _jobs.task_done()


def start() -> None:
    threading.Thread(target=_run, name="earmark-worker", daemon=True).start()
    for article_id in db.pending_ids():  # resume anything interrupted by a restart
        enqueue(article_id)
