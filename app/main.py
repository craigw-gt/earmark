"""Web app: routes for the library, article pages, sharing and the podcast feed."""
import hmac
import json
import re
import logging
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote, urlencode
from xml.sax.saxutils import escape

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from itsdangerous import BadSignature, URLSafeTimedSerializer

from . import config, db, extract, speechify, tags, tts, worker

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("earmark")
HERE = Path(__file__).resolve().parent

@asynccontextmanager
async def lifespan(_app):
    if not config.PASSCODE:
        raise RuntimeError("Set PASSCODE in the .env file before starting.")
    db.init()
    worker.start()
    tags.summarise_missing()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
signer = URLSafeTimedSerializer(config.SECRET_KEY, salt="earmark-session")
COOKIE = "earmark_session"


# ---------- helpers ----------

def duration_label(seconds) -> str:
    if not seconds:
        return ""
    m = round(seconds / 60)
    return "under a minute" if m < 1 else f"{m} min"


def date_label(ts) -> str:
    return datetime.fromtimestamp(ts).strftime("%-d %b %Y")


def when_label(ts) -> str:
    return datetime.fromtimestamp(ts).strftime("%-d %b at %H:%M")


templates.env.filters["duration"] = duration_label
templates.env.filters["date"] = date_label
templates.env.filters["isodate"] = lambda d: f"{datetime.strptime(d, '%Y-%m-%d').day} {datetime.strptime(d, '%Y-%m-%d'):%b %Y}"
templates.env.filters["when"] = when_label


def published_label(value) -> str:
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").strftime("%-d %b %Y")
    except ValueError:
        return str(value or "")


templates.env.filters["published"] = published_label
templates.env.globals["app_name"] = config.APP_NAME
templates.env.globals["now"] = time.time
templates.env.globals["ahead_of"] = worker.ahead_of
templates.env.globals["engine_of"] = worker.engine_of
templates.env.globals["helper_name"] = config.HELPER_NAME
templates.env.globals["voice_label"] = speechify.label


def voice_alert(request: Request) -> dict | None:
    """A problem with Speechify, shown as a warning on the owner's pages."""
    if not speechify.enabled() or not logged_in(request):
        return None
    return speechify.problem()


templates.env.globals["voice_alert"] = voice_alert

THEMES = {  # id: (label, stylesheet, browser bar colour)
    "deconstructivist": ("Deconstructivist", "app.css", "#16151a"),
    "editorial": ("Editorial", "editorial.css", "#e5e5e5"),
    "studio": ("Studio", "studio.css", "#ffffff"),
    "voicebox": ("VoiceBox", "voicebox.css", "#fafafa"),
}


def current_theme() -> dict:
    tid = db.setting("theme", lambda: config.THEME if config.THEME in THEMES else "deconstructivist")
    tid = tid if tid in THEMES else "deconstructivist"
    label, css, colour = THEMES[tid]
    return {"id": tid, "label": label, "css": css, "colour": colour}


templates.env.globals["theme"] = current_theme
def pinned_tags() -> list[str]:
    """Tags pinned to the front of the library's tag list, in the order pinned."""
    try:
        return [str(t) for t in json.loads(db.get_setting("tag_pins", "[]"))]
    except ValueError:
        return []


def tags_in_order() -> list[tuple[str, int, bool]]:
    """Every tag with its article count and whether it's pinned: pinned first,
    in the order they were pinned, then the rest by how many articles use them."""
    pins = [p.lower() for p in pinned_tags()]
    found = db.all_keywords()
    pinned = sorted((kv for kv in found if kv[0].lower() in pins), key=lambda kv: pins.index(kv[0].lower()))
    rest = [kv for kv in found if kv[0].lower() not in pins]
    return [(k, n, True) for k, n in pinned] + [(k, n, False) for k, n in rest]


templates.env.globals["tags_in_order"] = tags_in_order
from .updates import UPDATES  # noqa: E402
templates.env.globals["updates"] = UPDATES


def update_notes() -> dict[str, str]:
    """The owner's own extra detail on Update log entries, keyed "date|title"."""
    try:
        return json.loads(db.get_setting("update_notes") or "{}")
    except ValueError:
        return {}


templates.env.globals["update_notes"] = update_notes
templates.env.globals["autoplay_on"] = lambda: db.get_setting("autoplay", "on") != "off"


def logged_in(request: Request) -> bool:
    token = request.cookies.get(COOKIE)
    if not token:
        return False
    try:
        signer.loads(token, max_age=config.SESSION_DAYS * 86400)
        return True
    except BadSignature:
        return False


class NeedsLogin(Exception):
    def __init__(self, next_url: str):
        self.next_url = next_url


@app.exception_handler(NeedsLogin)
async def _needs_login(request: Request, exc: NeedsLogin):
    if request.headers.get("accept", "").startswith("application/json") or request.method != "GET":
        return JSONResponse({"error": "login required"}, status_code=401)
    return RedirectResponse(f"/login?next={quote(exc.next_url)}", status_code=303)


def require_login(request: Request) -> None:
    if not logged_in(request):
        nxt = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        raise NeedsLogin(nxt)


def article_or_404(article_id: str) -> dict:
    article = db.get(article_id)
    if not article:
        raise HTTPException(404, "Not found")
    return article


def add_url(url: str, lewis: bool = False) -> str:
    """Queue a URL, or return the existing article if it's already saved.
    lewis: the owner asked for Lewis rather than Speechify for this one."""
    url = url.strip()
    existing = db.get_by_url(url)
    if existing:
        if existing["status"] == "failed":
            worker.enqueue(existing["id"])
        return existing["id"]
    article_id = db.create(url, voice_pref="lewis" if lewis else None)
    worker.enqueue(article_id)
    return article_id


def add_text(text: str, lewis: bool = False) -> str:
    """Save pasted writing as an article. Its hashtags become its first tags,
    in the library's usual form where the tag already exists; inactive ones
    are left out. The title is made from the text once it's queued."""
    info = extract.pasted(text)
    known = {re.sub(r"\W", "", k.lower()): k for k, _ in db.all_keywords()}
    off = {re.sub(r"\W", "", t.lower()) for t in tags.inactive()}
    keywords: list[str] = []
    for h in info["hashtags"]:
        key = re.sub(r"\W", "", h.lower())
        if key in off or key in {re.sub(r"\W", "", k.lower()) for k in keywords}:
            continue
        keywords.append(known.get(key, h))
    first = " ".join(info["paragraphs"][0]) if info["paragraphs"] else "Pasted text"
    words = first.split()
    title = " ".join(words[:10]) + ("…" if len(words) > 10 else "")  # until the real one is made
    article_id = db.create_text(info["paragraphs"], title, keywords[:4], info["word_count"],
                                voice_pref="lewis" if lewis else None)
    worker.enqueue(article_id)
    return article_id


def share_url(article: dict) -> str | None:
    return f"{config.BASE_URL}/s/{article['share_token']}" if article.get("share_token") else None


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    return response


# ---------- login ----------

_failed: dict[str, list[float]] = {}


@app.get("/login")
def login_page(request: Request, next: str = "/"):
    return templates.TemplateResponse(request, "login.html", {"next": next, "error": None})


@app.post("/login")
def login(request: Request, passcode: str = Form(...), next: str = Form("/")):
    ip = request.client.host if request.client else "?"
    recent = [t for t in _failed.get(ip, []) if time.time() - t < 900]
    if len(recent) >= 8:
        return templates.TemplateResponse(
            request, "login.html", {"next": next, "error": "Too many attempts. Try again in 15 minutes."}, status_code=429
        )
    if not hmac.compare_digest(passcode.strip().encode(), config.PASSCODE.encode()):
        _failed[ip] = recent + [time.time()]
        return templates.TemplateResponse(request, "login.html", {"next": next, "error": "That passcode isn't right."}, status_code=401)
    _failed.pop(ip, None)
    dest = next if next.startswith("/") and not next.startswith("//") else "/"
    resp = RedirectResponse(dest, status_code=303)
    resp.set_cookie(
        COOKIE, signer.dumps("ok"), max_age=config.SESSION_DAYS * 86400,
        httponly=True, samesite="lax", secure=config.BASE_URL.startswith("https"),
    )
    return resp


@app.post("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=303)
    resp.delete_cookie(COOKIE)
    return resp


# ---------- pages ----------

@app.get("/")
def home(request: Request):
    require_login(request)
    recent = db.search(limit=8)
    qp = request.query_params
    def _int(k):
        try: return max(0, int(qp.get(k, 0)))
        except ValueError: return 0
    return templates.TemplateResponse(request, "home.html", {
        "recent": recent, "error": qp.get("error"),
        "added": _int("added"), "skipped": _int("skipped"), "max_batch": MAX_BATCH,
        "offer_lewis": speechify.enabled() and not speechify.lewis_only(),
    })


MAX_BATCH = 25


@app.post("/add")
def add(request: Request, url: str = Form(...), lewis: str = Form(""), kind: str = Form("auto")):
    """The Add box takes links (one or several) or pasted writing. Earmark
    decides which (see extract.paste_kind); the switch under the box can
    overrule it."""
    require_login(request)
    lewis_on = lewis == "1"
    found = extract.find_urls(url)
    as_text = kind == "text" or (kind != "links" and extract.paste_kind(url) == "text")
    if as_text:
        if len(extract.pasted(url)["paragraphs"]) == 0:
            return RedirectResponse("/?error=There's+no+text+there+to+read.", status_code=303)
        return RedirectResponse(f"/a/{add_text(url, lewis_on)}", status_code=303)
    if not found:
        return RedirectResponse("/?error=That+doesn't+look+like+a+link,+or+enough+text+to+read.", status_code=303)
    if len(found) == 1:
        return RedirectResponse(f"/a/{add_url(found[0], lewis_on)}", status_code=303)
    skipped = max(0, len(found) - MAX_BATCH)
    for u in found[:MAX_BATCH]:
        add_url(u, lewis_on)
    return RedirectResponse(f"/?added={len(found) - skipped}&skipped={skipped}", status_code=303)


@app.get("/share")
def share_target(request: Request, url: str = "", text: str = "", title: str = ""):
    """Android's share sheet lands here (see manifest share_target)."""
    require_login(request)
    if extract.paste_kind(text) == "text":  # a post's words, not just its link
        return RedirectResponse(f"/a/{add_text(text)}?shared=1", status_code=303)
    found = extract.find_url(url) or extract.find_url(text) or extract.find_url(title)
    if not found:
        return RedirectResponse("/?error=No+link+found+in+what+was+shared.", status_code=303)
    return RedirectResponse(f"/a/{add_url(found)}?shared=1", status_code=303)


@app.get("/library")
def library(request: Request, q: str = "", kw: str = "", fav: int = 0, unheard: int = 0, when: str = ""):
    require_login(request)
    fav, unheard = bool(fav), bool(unheard) and not fav
    when = when if when in db.WHEN else ""
    items = db.search(q=q.strip(), keyword=kw, favourites=fav, unheard=unheard, when=when, ordered=True)
    here = {"q": q, "kw": kw, "fav": int(fav), "unheard": int(unheard), "when": when}

    def link(**change) -> str:
        """This library view's address with some filters changed."""
        params = {k: v for k, v in {**here, **change}.items() if v}
        return "/library" + ("?" + urlencode(params) if params else "")

    return templates.TemplateResponse(
        request, "library.html",
        {"items": items, "q": q, "kw": kw, "fav": fav, "unheard": unheard, "when": when, "whens": db.WHEN,
         "link": link, "keywords": tags_in_order(),
         "draggable": not (q.strip() or kw or fav or unheard or when) and len(items) > 1},
    )


@app.post("/library/order")
async def library_order(request: Request):
    """Drag to reorder: the whole library list, top first."""
    require_login(request)
    body = await request.json()
    ids = [str(i) for i in body.get("ids", []) if isinstance(i, str)][:1000]
    db.set_order(ids)
    return {"ok": True}


@app.get("/a/{article_id}")
def article_page(request: Request, article_id: str):
    require_login(request)
    article = article_or_404(article_id)
    return templates.TemplateResponse(
        request, "article.html",
        {
            "a": article, "public": False, "audio_url": f"/a/{article_id}/audio.mp3?v={int(article.get('duration') or 0)}",
            "intro": tts.intro_line(article) if article["status"] == "ready" else "",
            "share_url": share_url(article), "discuss_prompt": config.DISCUSS_PROMPT,
            "notes": db.notes_for(article) if article["status"] == "ready" else [],
        },
    )


FINISHED = 10  # seconds from the end that count as "listened to" (matches article.js)


def finished(a: dict) -> bool:
    return bool(a.get("position") and a.get("duration") and a["position"] >= a["duration"] - FINISHED)


@app.get("/a/{article_id}/next")
def next_article(request: Request, article_id: str, q: str = "", kw: str = "", fav: int = 0, when: str = ""):
    """For autoplay: the next article down the list this one was opened from
    (the library in your dragged order, with its search, tag or Favourites
    filter if it had one), skipping ones already listened to or not voiced yet."""
    require_login(request)
    items = db.search(q=q.strip(), keyword=kw, favourites=bool(fav), when=when if when in db.WHEN else "",
                      limit=1000, ordered=True)
    if article_id not in [a["id"] for a in items]:
        items = db.search(limit=1000, ordered=True)
    ids = [a["id"] for a in items]
    start = ids.index(article_id) + 1 if article_id in ids else 0
    for a in items[start:]:
        if a["status"] == "ready" and not finished(a):
            return {"id": a["id"], "title": a["title"]}
    return {"id": None}


@app.post("/tags/pin")
def pin_tag(request: Request, name: str = Form(...)):
    """Pin a tag to the front of the library's tag list, or unpin it."""
    require_login(request)
    pins = pinned_tags()
    if name.lower() in [p.lower() for p in pins]:
        pins = [p for p in pins if p.lower() != name.lower()]
    else:
        pins.append(name)
    db.put_setting("tag_pins", json.dumps(pins))
    return RedirectResponse("/settings#tags", status_code=303)


@app.post("/tags/remove")
def remove_tag(request: Request, name: str = Form(...)):
    """Make a tag inactive: take it off every article, and never add it
    automatically again (see tags.deactivate)."""
    require_login(request)
    count = tags.deactivate(name)
    db.put_setting("tag_pins", json.dumps([p for p in pinned_tags() if p.lower() != name.lower()]))
    return RedirectResponse(f"/settings?untagged={quote(name)}&from={count}&tab=inactive#tags", status_code=303)


@app.post("/tags/reactivate")
def reactivate_tag(request: Request, name: str = Form(...)):
    """Turn an inactive tag back on, and add it to every article it fits."""
    require_login(request)
    added = tags.reactivate(name)
    return RedirectResponse(f"/settings?retagged={quote(name)}&added={added}#tags", status_code=303)


@app.post("/updates/note")
async def save_update_note(request: Request):
    """Add, change or clear the owner's extra detail on an Update log entry."""
    require_login(request)
    body = await request.json()
    key = str(body.get("key", ""))
    if key not in {f"{d}|{t}" for d, t, _ in UPDATES}:
        raise HTTPException(404, "No such update")
    text = str(body.get("text", "")).strip()[:4000]
    notes = update_notes()
    if text:
        notes[key] = text
    else:
        notes.pop(key, None)
    db.put_setting("update_notes", json.dumps(notes))
    return {"text": text}


@app.post("/settings/autoplay")
def set_autoplay(request: Request, autoplay: str = Form(...)):
    require_login(request)
    db.put_setting("autoplay", "off" if autoplay == "off" else "on")
    return RedirectResponse("/settings#playback", status_code=303)


@app.get("/a/{article_id}/status")
def article_status(request: Request, article_id: str):
    require_login(request)
    a = article_or_404(article_id)
    return {"status": a["status"], "progress": a["progress"], "error": a["error"], "title": a["title"],
            "ahead": worker.ahead_of(a["id"]), "where": "helper" if a["helper_token"] else "server",
            "engine": worker.engine_of(a)}


@app.get("/a/{article_id}/audio.mp3")
def article_audio(request: Request, article_id: str):
    require_login(request)
    return _audio(article_or_404(article_id))


@app.post("/a/{article_id}/position")
async def save_position(request: Request, article_id: str):
    """Where you stopped listening, so any device can carry on from there.
    The player also sends this as a beacon when the page closes, so the body
    may arrive as plain text rather than JSON."""
    require_login(request)
    a = article_or_404(article_id)
    try:
        at = float(json.loads(await request.body()).get("at"))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(400, "Bad position")
    at = round(max(0.0, min(at, float(a["duration"] or 0))), 1)
    db.update(article_id, position=at, position_at=time.time())
    return {"position": at}


@app.post("/a/{article_id}/favourite")
def toggle_favourite(request: Request, article_id: str):
    require_login(request)
    a = article_or_404(article_id)
    db.update(article_id, favourite=0 if a["favourite"] else 1)
    return {"favourite": not a["favourite"]}


@app.post("/a/{article_id}/title")
async def rename(request: Request, article_id: str):
    """Rename an article (the pencil on its card). The audio isn't remade, so
    its spoken introduction keeps the old title."""
    require_login(request)
    article_or_404(article_id)
    body = await request.json()
    title = re.sub(r"\s+", " ", str(body.get("title", ""))).strip()[:300]
    if not title:
        raise HTTPException(400, "The title can't be empty")
    db.update(article_id, title=title)
    return {"title": title}


@app.post("/a/{article_id}/revoice")
async def revoice(request: Request, article_id: str):
    """Make an article's audio again with Speechify (the refresh icon by "AI
    voice" on its card). With {"check": true} it only says whether it can and
    how much of the month's allowance it would use."""
    require_login(request)
    a = article_or_404(article_id)
    body = await request.json() if request.headers.get("content-length") not in (None, "0") else {}
    if a["status"] != "ready":
        return JSONResponse({"error": "This article is still being voiced."}, status_code=409)
    chars = speechify.estimate(a)
    left = max(config.SPEECHIFY_MONTHLY - speechify.used(), 0)
    if not speechify.enabled():
        why = "Speechify isn't set up, so it would be Lewis again."
    elif speechify.lewis_only():
        why = "Always Lewis is switched on under Settings, Voices."
    elif speechify.problem():
        why = "Speechify isn't working right now. Try again later."
    elif speechify.allowance_full():
        why = "This month's Speechify allowance is used up. It comes back on the 1st."
    elif not speechify.fits(chars):
        why = "Not enough of this month's Speechify allowance is left for this article."
    else:
        why = ""
    if why:
        return JSONResponse({"error": why}, status_code=409)
    if body.get("check"):
        return {"chars": chars, "left": left, "voice": speechify.label(speechify.choose_voice(a["author"]))}
    worker.revoice(article_id)
    return {"ok": True}


@app.post("/a/{article_id}/keywords")
async def set_keywords(request: Request, article_id: str):
    require_login(request)
    a = article_or_404(article_id)
    body = await request.json()
    known = {k.lower(): k for k, _ in db.all_keywords()}
    clean: list[str] = []
    for k in body.get("keywords", [])[:20]:
        k = tags.clean_name(k)
        if k and k.lower() not in {c.lower() for c in clean}:
            clean.append(known.get(k.lower(), k))  # use the library's usual capitals
    # Remember tags taken off by hand, so automatic tagging never puts them back.
    removed = {t.lower(): t for t in json.loads(a.get("tags_removed") or "[]")}
    now = {c.lower() for c in clean}
    for k in a["keywords"]:
        if k.lower() not in now:
            removed[k.lower()] = k
    for k in now:
        removed.pop(k, None)
    db.update(article_id, keywords=clean, tags_removed=json.dumps(list(removed.values())))
    tags.reactivate_quietly(clean)  # adding an inactive tag by hand turns it back on
    return {"keywords": clean}


def _note_text(body: dict) -> str:
    text = str(body.get("text", "")).strip()
    if not text:
        raise HTTPException(400, "Note is empty")
    return text[:5000]


@app.post("/a/{article_id}/notes")
async def add_note(request: Request, article_id: str):
    require_login(request)
    a = article_or_404(article_id)
    body = await request.json()
    try:
        at = max(0.0, min(float(body.get("at", 0)), float(a["duration"] or 0)))
    except (TypeError, ValueError):
        raise HTTPException(400, "Bad timestamp")
    return db.add_note(a, round(at, 2), _note_text(body))


@app.post("/a/{article_id}/notes/{note_id}")
async def edit_note(request: Request, article_id: str, note_id: int):
    require_login(request)
    if not db.update_note(article_id, note_id, _note_text(await request.json())):
        raise HTTPException(404)
    return {"ok": True}


@app.post("/a/{article_id}/notes/{note_id}/delete")
def remove_note(request: Request, article_id: str, note_id: int):
    require_login(request)
    if not db.delete_note(article_id, note_id):
        raise HTTPException(404)
    return {"ok": True}


@app.post("/a/{article_id}/share")
def make_share(request: Request, article_id: str):
    require_login(request)
    a = article_or_404(article_id)
    if not a["share_token"]:
        db.update(article_id, share_token=secrets.token_urlsafe(16))
        a = db.get(article_id)
    return {"url": share_url(a)}


@app.post("/a/{article_id}/unshare")
def stop_share(request: Request, article_id: str):
    require_login(request)
    article_or_404(article_id)
    db.update(article_id, share_token=None)
    return {"ok": True}


@app.post("/a/{article_id}/retry")
def retry(request: Request, article_id: str):
    require_login(request)
    article_or_404(article_id)
    db.update(article_id, status="queued", error=None, progress=0)
    worker.enqueue(article_id)
    return RedirectResponse(f"/a/{article_id}", status_code=303)


@app.post("/a/{article_id}/delete")
def delete(request: Request, article_id: str):
    require_login(request)
    article_or_404(article_id)
    (config.AUDIO_DIR / f"{article_id}.mp3").unlink(missing_ok=True)
    db.delete(article_id)
    worker.helper_finished(article_id)
    if "application/json" in request.headers.get("accept", ""):
        return {"ok": True}  # the delete button on a card
    return RedirectResponse("/library", status_code=303)


# ---------- helper computer (scripts/helper.py) ----------
# A computer of yours can voice articles faster than a small server. It signs
# in with HELPER_KEY, takes waiting articles, and sends back finished audio.
# With no HELPER_KEY set, these addresses don't exist.

MAX_UPLOAD = 200 * 1024 * 1024  # about 50 hours of 64k speech


def require_helper(request: Request) -> None:
    given = request.headers.get("authorization", "")
    if not config.HELPER_KEY or not hmac.compare_digest(given.encode(), f"Bearer {config.HELPER_KEY}".encode()):
        raise HTTPException(404, "Not found")
    worker.helper_seen()


def _helper_article(article_id: str, token: str) -> dict:
    a = db.get(article_id)
    if not a:
        worker.helper_finished(article_id)
        raise HTTPException(410, "Deleted")
    if not a["helper_token"] or not hmac.compare_digest(a["helper_token"].encode(), str(token).encode()):
        raise HTTPException(409, "The server has taken this one back")
    return a


def _text(v, limit: int) -> str | None:
    return str(v).strip()[:limit] or None if v is not None else None


def _clean_info(d: dict) -> dict:
    """Check the article details a helper sends, keeping only what we expect."""
    try:
        paragraphs = [[str(s)[:5000] for s in p][:500] for p in d["paragraphs"]][:2000]
        out = {
            "title": _text(d.get("title"), 500) or "Untitled",
            "author": _text(d.get("author"), 200),
            "site": _text(d.get("site"), 200),
            "published": _text(d.get("published"), 40),
            "paragraphs": paragraphs,
            "word_count": int(d.get("word_count") or 0),
            "keywords": [str(k).strip().lower()[:40] for k in d.get("keywords", [])][:20],
        }
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Bad article details")
    return out


def _clean_segments(segs) -> list[dict]:
    try:
        return [{"start": float(x["start"]), "end": float(x["end"]), "p": int(x["p"]), "s": int(x["s"])}
                for x in segs][:50000]
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "Bad timings")


@app.post("/helper/claim")
def helper_claim(request: Request):
    require_helper(request)
    return {"job": worker.helper_claim()}


@app.post("/helper/{article_id}/progress")
async def helper_progress(request: Request, article_id: str):
    require_helper(request)
    body = await request.json()
    _helper_article(article_id, body.get("token", ""))
    fields = {"helper_at": time.time()}
    try:
        fields["progress"] = round(max(0.0, min(float(body.get("progress", 0)), 1.0)), 3)
    except (TypeError, ValueError):
        pass
    if isinstance(body.get("info"), dict):
        fields.update(_clean_info(body["info"]))
    db.update(article_id, **fields)
    return {"ok": True}


@app.post("/helper/{article_id}/done")
def helper_done(request: Request, article_id: str, token: str = Form(...), meta: str = Form(...),
                audio: UploadFile = File(...)):
    require_helper(request)
    _helper_article(article_id, token)
    try:
        m = json.loads(meta)
        duration = float(m["duration"])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, "Bad details")
    info = _clean_info(m)
    segments = _clean_segments(m.get("segments", []))
    head = audio.file.read(3)
    if not (head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)):
        raise HTTPException(400, "That isn't an MP3")
    tmp = config.AUDIO_DIR / f"{article_id}.upload.mp3"
    size = len(head)
    try:
        with open(tmp, "wb") as out:
            out.write(head)
            while chunk := audio.file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "Audio too large")
                out.write(chunk)
        _helper_article(article_id, token)  # still ours, and not deleted meanwhile?
        tmp.replace(config.AUDIO_DIR / f"{article_id}.mp3")
    finally:
        tmp.unlink(missing_ok=True)
    db.update(article_id, **info, segments=segments, duration=round(duration, 3), status="ready", progress=1,
              error=None, helper_token=None, helper_at=None, voice=None)
    worker.helper_finished(article_id)
    tags.tag_later(article_id)
    log.info("helper finished %s (%.0fs audio)", article_id, duration)
    return {"ok": True}


@app.post("/helper/{article_id}/failed")
async def helper_failed(request: Request, article_id: str):
    """final: the article itself can't be read, so mark it failed.
    Otherwise something went wrong on the helper, so the server tries instead."""
    require_helper(request)
    body = await request.json()
    _helper_article(article_id, body.get("token", ""))
    if body.get("final"):
        db.update(article_id, status="failed", error=_text(body.get("error"), 300) or "Couldn't read that page.",
                  helper_token=None, helper_at=None)
        worker.helper_finished(article_id)
    else:
        log.info("helper couldn't voice %s (%s), voicing it here", article_id, _text(body.get("error"), 200))
        worker.helper_release(article_id)
    return {"ok": True}


@app.get("/settings")
def settings_page(request: Request):
    require_login(request)
    feed = f"{config.BASE_URL}/f/{db.feed_token()}/feed.xml"
    return templates.TemplateResponse(
        request, "settings.html",
        {"feed_url": feed, "themes": THEMES, "speechify_on": speechify.enabled(),
         "lewis_only": speechify.lewis_only(), "problem": speechify.problem(),
         "used": speechify.used(), "allowance": config.SPEECHIFY_MONTHLY,
         "full": speechify.allowance_full(), "month": datetime.now().strftime("%B"),
         "checked": float(db.get_setting("speechify_checked") or 0) or None,
         "checked_now": request.query_params.get("checked"),
         "topics": tags.topics(), "applied": request.query_params.get("applied"),
         "untagged": request.query_params.get("untagged"), "untagged_from": request.query_params.get("from"),
         "retagged": request.query_params.get("retagged"), "retagged_added": request.query_params.get("added"),
         "inactive_tags": tags.inactive(), "tag_tab": request.query_params.get("tab", "active")},
    )


# ---------- tag topics (see tags.py) ----------

def _topic_index(name: str) -> int:
    for i, t in enumerate(tags.topics()):
        if t["name"].lower() == name.lower():
            return i
    raise HTTPException(404, "No such topic")


@app.post("/topics/add")
def topic_add(request: Request, name: str = Form(...)):
    require_login(request)
    name = tags.clean_name(name)
    items = tags.topics()
    if name and name.lower() not in {t["name"].lower() for t in items}:
        has_articles = any(a["status"] == "ready" for a in db.search(limit=5))
        items.append({"name": name, "applied": not has_articles})
        tags.save_topics(items)
        if has_articles:
            return RedirectResponse(f"/topics/apply?name={quote(name)}", status_code=303)
    return RedirectResponse("/settings#topics", status_code=303)


@app.post("/topics/rename")
def topic_rename(request: Request, name: str = Form(...), new: str = Form(...)):
    require_login(request)
    items = tags.topics()
    i = _topic_index(name)
    new = tags.clean_name(new)
    if new and new != items[i]["name"] and new.lower() not in {t["name"].lower() for j, t in enumerate(items) if j != i}:
        items[i] = {"name": new, "applied": False}  # new wording, new meaning: check older articles again
        tags.save_topics(items)
    return RedirectResponse("/settings#topics", status_code=303)


@app.post("/topics/remove")
def topic_remove(request: Request, name: str = Form(...)):
    require_login(request)
    items = tags.topics()
    del items[_topic_index(name)]
    tags.save_topics(items)
    return RedirectResponse("/settings#topics", status_code=303)


@app.get("/topics/apply")
def topic_review(request: Request, name: str):
    require_login(request)
    topic = tags.topics()[_topic_index(name)]
    return templates.TemplateResponse(request, "topics_apply.html", {"topic": topic, "matches": tags.matches(topic["name"])})


@app.post("/topics/apply")
async def topic_apply(request: Request):
    require_login(request)
    form = await request.form()
    items = tags.topics()
    i = _topic_index(str(form.get("name", "")))
    name = items[i]["name"]
    ticked = set(form.getlist("tick"))
    for article_id in form.getlist("shown"):
        a = db.get(article_id)
        if not a:
            continue
        if article_id in ticked:
            if name.lower() not in {k.lower() for k in a["keywords"]}:
                db.update(article_id, keywords=a["keywords"] + [name])
                tags.reactivate_quietly([name])
        else:  # turned down: never suggest it for this article again
            removed = json.loads(a.get("tags_removed") or "[]")
            if name.lower() not in {t.lower() for t in removed}:
                db.update(article_id, tags_removed=json.dumps(removed + [name]))
    items[i]["applied"] = True
    tags.save_topics(items)
    return RedirectResponse(f"/settings?applied={len(ticked)}#topics", status_code=303)


@app.post("/settings/voice")
def set_voice_mode(request: Request, mode: str = Form(...)):
    require_login(request)
    speechify.set_lewis_only(mode == "lewis")
    return RedirectResponse("/settings#voice", status_code=303)


@app.post("/settings/voice/check")
def check_voice(request: Request):
    require_login(request)
    ok = speechify.check()
    return RedirectResponse(f"/settings?checked={'ok' if ok else 'fail'}#voice", status_code=303)


@app.post("/settings/theme")
def set_theme(request: Request, theme: str = Form(...)):
    require_login(request)
    if theme in THEMES:
        db.put_setting("theme", theme)
    return RedirectResponse("/settings", status_code=303)


# ---------- lab: throwaway prototypes (see app/lab.py) ----------

from . import lab  # noqa: E402

lab.register(app, templates, require_login)
templates.env.globals["lab_experiments"] = lab.EXPERIMENTS


# ---------- public share pages (one article, read-only) ----------

def _shared(token: str) -> dict:
    a = db.get_by_share(token)
    if not a or a["status"] != "ready":
        raise HTTPException(404, "This link has been switched off or doesn't exist.")
    return a


@app.get("/s/{token}")
def shared_page(request: Request, token: str):
    a = _shared(token)
    return templates.TemplateResponse(
        request, "article.html",
        {"a": a, "public": True, "audio_url": f"/s/{token}/audio.mp3", "intro": tts.intro_line(a),
         "share_url": None, "discuss_prompt": config.DISCUSS_PROMPT, "notes": []},
    )


@app.get("/s/{token}/audio.mp3")
def shared_audio(token: str):
    return _audio(_shared(token))


# ---------- podcast feed (token in URL, because podcast apps can't log in) ----------

def _check_feed(token: str) -> None:
    if not hmac.compare_digest(token.encode(), db.feed_token().encode()):
        raise HTTPException(404)


def _audio(a: dict):
    path = config.AUDIO_DIR / f"{a['id']}.mp3"
    if a["status"] != "ready" or not path.exists():
        raise HTTPException(404, "Audio not ready")
    return FileResponse(path, media_type="audio/mpeg", filename=f"{a['id']}.mp3", content_disposition_type="inline")


@app.get("/f/{token}/audio/{article_id}.mp3")
def feed_audio(token: str, article_id: str):
    _check_feed(token)
    return _audio(article_or_404(article_id))


@app.get("/f/{token}/transcript/{article_id}.vtt")
def feed_transcript(token: str, article_id: str):
    _check_feed(token)
    a = article_or_404(article_id)
    if a["status"] != "ready":
        raise HTTPException(404)
    return PlainTextResponse(tts.vtt(a), media_type="text/vtt; charset=utf-8")


@app.get("/f/{token}/feed.xml")
def feed(token: str):
    _check_feed(token)
    base = f"{config.BASE_URL}/f/{token}"
    items = [a for a in db.search(limit=300) if a["status"] == "ready"]
    out = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" '
        'xmlns:podcast="https://podcastindex.org/namespace/1.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">',
        "<channel>",
        f"<title>{escape(config.APP_NAME)}</title>",
        f"<link>{escape(config.BASE_URL)}</link>",
        "<description>Articles saved to listen to later. Private feed.</description>",
        "<language>en-gb</language>",
        "<itunes:block>Yes</itunes:block>",
        "<podcast:locked>yes</podcast:locked>",
        f'<itunes:image href="{escape(config.BASE_URL)}/static/icons/cover-1400.png"/>',
        f"<image><url>{escape(config.BASE_URL)}/static/icons/cover-1400.png</url><title>{escape(config.APP_NAME)}</title><link>{escape(config.BASE_URL)}</link></image>",
    ]
    for a in items:
        size = (config.AUDIO_DIR / f"{a['id']}.mp3").stat().st_size if (config.AUDIO_DIR / f"{a['id']}.mp3").exists() else 0
        summary = " ".join(a["paragraphs"][0]) if a["paragraphs"] else ""
        desc = f"{a.get('site') or ''}. {summary}" + (f"\n\nOriginal: {a['url']}" if a["url"] else "")
        link = a["url"] or f"{config.BASE_URL}/a/{a['id']}"  # pasted text has no page of its own
        out += [
            "<item>",
            f"<title>{escape(a['title'] or 'Untitled')}</title>",
            f"<guid isPermaLink=\"false\">{a['id']}</guid>",
            f"<link>{escape(link)}</link>",
            f"<pubDate>{format_datetime(datetime.fromtimestamp(a['added_at'], tz=timezone.utc))}</pubDate>",
            f"<description>{escape(desc)}</description>",
            f'<enclosure url="{base}/audio/{a["id"]}.mp3" length="{size}" type="audio/mpeg"/>',
            f"<itunes:duration>{int(a['duration'] or 0)}</itunes:duration>",
            f"<itunes:author>{escape(a.get('site') or '')}</itunes:author>",
            f'<podcast:transcript url="{base}/transcript/{a["id"]}.vtt" type="text/vtt" language="en"/>',
            "</item>",
        ]
    out += ["</channel>", "</rss>"]
    return Response("\n".join(out), media_type="application/rss+xml; charset=utf-8")


# ---------- PWA plumbing ----------

@app.get("/manifest.webmanifest")
def manifest():
    return JSONResponse(
        {
            "name": config.APP_NAME,
            "short_name": config.APP_NAME,
            "description": "Save articles and listen to them later.",
            "start_url": "/",
            "scope": "/",
            "display": "standalone",
            "background_color": "#f0efe9",
            "theme_color": "#16151a",
            "icons": [
                {"src": "/static/icons/icon-192.png", "sizes": "192x192", "type": "image/png"},
                {"src": "/static/icons/icon-512.png", "sizes": "512x512", "type": "image/png"},
                {"src": "/static/icons/maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
            ],
            "share_target": {
                "action": "/share",
                "method": "GET",
                "params": {"title": "title", "text": "text", "url": "url"},
            },
        },
        media_type="application/manifest+json",
    )


@app.get("/sw.js")
def service_worker():
    return FileResponse(HERE / "static" / "sw.js", media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/robots.txt")
def robots():
    return PlainTextResponse("User-agent: *\nDisallow: /\n")
