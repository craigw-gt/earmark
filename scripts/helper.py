"""Voice articles for your Earmark server on this computer.

A laptop or desktop voices articles several times faster than a small server.
While this runs, it takes waiting articles from the server, voices them here
and sends the finished audio back. When it stops (or the computer sleeps),
the server goes back to voicing everything itself.

Set-up (see SETUP.md, "Voice on your own computer"):
  1. On the server, add HELPER_KEY=<a long random string> to /opt/earmark/.env
     and restart Earmark.
  2. Here, create .env.helper in the project folder with:
       EARMARK_SERVER=https://yourname.duckdns.org
       HELPER_KEY=<the same string>
  3. Install the extras and run it:
       uv pip install -r requirements-helper.txt
       bash scripts/download_models.sh
       .venv/bin/python scripts/helper.py
"""
import json
import logging
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_env(ROOT / ".env.helper")
os.environ.setdefault("DATA_DIR", str(ROOT / "data" / "helper"))  # scratch space, not a library
if not os.environ.get("FFMPEG"):
    try:
        import imageio_ffmpeg  # bundles an ffmpeg, so nothing else needs installing

        os.environ["FFMPEG"] = imageio_ffmpeg.get_ffmpeg_exe()
    except ImportError:
        pass

import httpx  # noqa: E402

from app import config, extract, tts  # noqa: E402

log = logging.getLogger("earmark.helper")
POLL = 5  # seconds between check-ins when there's nothing to do


class Gone(Exception):
    """The server deleted the article or took it back."""


class Server:
    def __init__(self, base: str, key: str):
        self.http = httpx.Client(base_url=base.rstrip("/"), headers={"Authorization": f"Bearer {key}"},
                                 timeout=30, follow_redirects=False)

    def post(self, path: str, **kw) -> httpx.Response:
        r = self.http.post(path, **kw)
        if r.status_code in (409, 410):
            raise Gone(r.text)
        if r.status_code == 404:
            raise SystemExit("The server didn't accept the helper key. Check HELPER_KEY matches on both sides.")
        r.raise_for_status()
        return r


def voice(server: Server, job: dict) -> None:
    aid, token, url = job["id"], job["token"], job["url"]
    started = time.time()
    try:
        html = extract.fetch(url)
        info = extract.extract(html, url)
        info["keywords"] = extract.suggest_keywords(info["title"], info["paragraphs"])
    except extract.ExtractError as e:
        server.post(f"/helper/{aid}/failed", json={"token": token, "error": str(e), "final": True})
        log.info("couldn't read %s: %s", url, e)
        return
    log.info("voicing: %s", info["title"])
    server.post(f"/helper/{aid}/progress", json={"token": token, "progress": 0, "info": info})

    last = {"p": 0.0, "t": time.time()}

    def progress(p: float):
        if p - last["p"] >= 0.02 or time.time() - last["t"] > 20:
            last.update(p=p, t=time.time())
            try:
                server.post(f"/helper/{aid}/progress", json={"token": token, "progress": round(p, 3)})
            except httpx.HTTPError:
                pass  # a blip; carry on, and the final upload will tell

    out = config.AUDIO_DIR / f"{aid}.mp3"
    try:
        segments, duration = tts.render({**info, "url": url}, out, progress)
        meta = json.dumps({**info, "segments": segments, "duration": duration})
        for attempt in range(4):
            try:
                with open(out, "rb") as f:
                    server.post(f"/helper/{aid}/done", data={"token": token, "meta": meta},
                                files={"audio": (f"{aid}.mp3", f, "audio/mpeg")}, timeout=300)
                break
            except httpx.HTTPError as e:
                if attempt == 3:
                    raise
                log.warning("upload failed (%s), retrying", e)
                time.sleep(5 * (attempt + 1))
        log.info("done in %.0fs: %.0f min of audio", time.time() - started, duration / 60)
    finally:
        out.unlink(missing_ok=True)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # don't log every check-in
    logging.getLogger("phonemizer").setLevel(logging.ERROR)  # chatty, and harmless
    base, key = os.environ.get("EARMARK_SERVER", ""), os.environ.get("HELPER_KEY", "")
    if not base or not key:
        raise SystemExit("Set EARMARK_SERVER and HELPER_KEY in .env.helper (see the top of this file).")
    if not config.MODEL_FILE.exists():
        raise SystemExit("The voice model is missing. Run: bash scripts/download_models.sh")
    server = Server(base, key)
    log.info("Connected to %s. Waiting for articles (Ctrl+C to stop).", base)
    tts.engine()  # load the model now, so the first article starts straight away
    wait = POLL
    while True:
        try:
            job = server.post("/helper/claim").json()["job"]
            wait = POLL
        except httpx.HTTPError as e:
            log.warning("can't reach the server (%s); trying again in %ss", e.__class__.__name__, wait)
            time.sleep(wait)
            wait = min(wait * 2, 60)
            continue
        if not job:
            time.sleep(POLL)
            continue
        try:
            voice(server, job)
        except Gone:
            log.info("the server took %s back or it was deleted; moving on", job["id"])
        except Exception as e:
            log.exception("couldn't voice %s", job["id"])
            try:
                server.post(f"/helper/{job['id']}/failed",
                            json={"token": job["token"], "error": e.__class__.__name__, "final": False})
            except Exception:
                pass  # the server takes it back on its own after a few minutes


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
