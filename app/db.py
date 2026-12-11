"""SQLite storage. One table of articles plus a small settings table."""
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id          TEXT PRIMARY KEY,
    url         TEXT NOT NULL,
    title       TEXT,
    author      TEXT,
    site        TEXT,
    published   TEXT,
    added_at    REAL NOT NULL,
    status      TEXT NOT NULL DEFAULT 'queued',  -- queued | processing | ready | failed
    progress    REAL NOT NULL DEFAULT 0,
    error       TEXT,
    paragraphs  TEXT,          -- JSON: list of paragraphs, each a list of sentences
    segments    TEXT,          -- JSON: [{start, end, p, s}] timing per sentence
    keywords    TEXT NOT NULL DEFAULT '[]',
    favourite   INTEGER NOT NULL DEFAULT 0,
    duration    REAL,
    word_count  INTEGER,
    share_token TEXT UNIQUE,
    helper_token TEXT,         -- set while a helper computer is voicing it
    helper_at   REAL,          -- last time that helper reported progress
    position    REAL,          -- seconds listened to, saved by the player (duration = finished)
    position_at REAL,          -- when that was saved
    voice       TEXT,          -- Speechify voice id, or NULL for Lewis (Kokoro)
    vectors     BLOB,          -- the text as embedding vectors (float16), for matching tag topics
    tags_auto   TEXT,          -- JSON: the tags last picked automatically (the rest were added by hand)
    tags_removed TEXT,         -- JSON: tags the owner removed or turned down, never re-added
    voice_pref  TEXT,          -- 'lewis' when the owner asked for Lewis when adding it
    sort_key    REAL,          -- the owner's dragged order (higher is nearer the top); NULL means added_at
    summary     TEXT,          -- JSON [[paragraph, sentence], ...]: the article's own sentences that sum it up
    source      TEXT           -- 'text' when pasted in as text (url is then empty), NULL for a web page
);
CREATE INDEX IF NOT EXISTS idx_articles_added ON articles(added_at DESC);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notes (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id  TEXT NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
    at          REAL NOT NULL,         -- seconds into the audio
    text        TEXT NOT NULL,
    created_at  REAL NOT NULL,
    updated_at  REAL
);
CREATE INDEX IF NOT EXISTS idx_notes_article ON notes(article_id, at);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    with db() as c:
        c.executescript(SCHEMA)
        cols = {r["name"] for r in c.execute("PRAGMA table_info(articles)")}
        for name, kind in (("helper_token", "TEXT"), ("helper_at", "REAL"), ("position", "REAL"), ("position_at", "REAL"),
                           ("voice", "TEXT"), ("vectors", "BLOB"), ("tags_auto", "TEXT"), ("tags_removed", "TEXT"), ("voice_pref", "TEXT"), ("sort_key", "REAL"), ("summary", "TEXT"), ("source", "TEXT")):
            if name not in cols:  # databases made before the helper existed
                c.execute(f"ALTER TABLE articles ADD COLUMN {name} {kind}")


def setting(key: str, make_default=None) -> str:
    """Read a setting, creating it with make_default() if missing."""
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if row:
            return row["value"]
        value = make_default() if make_default else ""
        c.execute("INSERT INTO settings(key, value) VALUES(?, ?)", (key, value))
        return value


def get_setting(key: str, default: str = "") -> str:
    with db() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default


def put_setting(key: str, value: str) -> None:
    with db() as c:
        c.execute("INSERT INTO settings(key, value) VALUES(?, ?) "
                  "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def feed_token() -> str:
    """Secret part of the podcast feed URL. Podcast apps cannot log in, so
    the feed and its audio are protected by this long random token instead."""
    return setting("feed_token", lambda: secrets.token_urlsafe(24))


def new_id() -> str:
    return secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")


def to_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    d = dict(row)
    d["keywords"] = json.loads(d.get("keywords") or "[]")
    d["paragraphs"] = json.loads(d["paragraphs"]) if d.get("paragraphs") else []
    d["segments"] = json.loads(d["segments"]) if d.get("segments") else []
    d["summary"] = json.loads(d["summary"]) if d.get("summary") else None
    return d


def get(article_id: str) -> dict | None:
    with db() as c:
        return to_dict(c.execute("SELECT * FROM articles WHERE id=?", (article_id,)).fetchone())


def get_by_share(token: str) -> dict | None:
    with db() as c:
        return to_dict(c.execute("SELECT * FROM articles WHERE share_token=?", (token,)).fetchone())


def get_by_url(url: str) -> dict | None:
    with db() as c:
        return to_dict(c.execute("SELECT * FROM articles WHERE url=?", (url,)).fetchone())


def create(url: str, voice_pref: str | None = None) -> str:
    article_id = new_id()
    with db() as c:
        c.execute(
            "INSERT INTO articles(id, url, added_at, status, voice_pref) VALUES(?, ?, ?, 'queued', ?)",
            (article_id, url, time.time(), voice_pref),
        )
    return article_id


def create_text(paragraphs: list, title: str, keywords: list[str], word_count: int,
                voice_pref: str | None = None) -> str:
    """An article pasted in as text: there's no page to fetch, so it goes
    straight to voicing. Its hashtags are its first tags (kept like tags
    added by hand)."""
    article_id = new_id()
    with db() as c:
        c.execute(
            "INSERT INTO articles(id, url, title, site, added_at, status, voice_pref, source, paragraphs, keywords,"
            " tags_auto, word_count) VALUES(?, '', ?, 'Pasted text', ?, 'queued', ?, 'text', ?, ?, '[]', ?)",
            (article_id, title, time.time(), voice_pref, json.dumps(paragraphs), json.dumps(keywords), word_count),
        )
    return article_id


def update(article_id: str, **fields) -> None:
    if not fields:
        return
    for k in ("keywords", "paragraphs", "segments"):
        if k in fields and not isinstance(fields[k], str):
            fields[k] = json.dumps(fields[k])
    cols = ", ".join(f"{k}=?" for k in fields)
    with db() as c:
        c.execute(f"UPDATE articles SET {cols} WHERE id=?", (*fields.values(), article_id))


def delete(article_id: str) -> None:
    with db() as c:
        c.execute("DELETE FROM articles WHERE id=?", (article_id,))


# Library date filter (by date added): id: (label, months, older than that?)
WHEN = {"3m": ("3 months", 3, False), "6m": ("6 months", 6, False),
        "12m": ("12 months", 12, False), "older": ("Older", 12, True)}


def search(q: str = "", keyword: str = "", favourites: bool = False, limit: int = 200,
           ordered: bool = False, unheard: bool = False, when: str = "") -> list[dict]:
    """Articles, newest first, or in the owner's dragged order when ordered is set."""
    sql = ("SELECT *, (SELECT COUNT(*) FROM notes n WHERE n.article_id = articles.id) AS note_count"
           " FROM articles WHERE 1=1")
    args: list = []
    if q:
        like = f"%{q}%"
        sql += (" AND (title LIKE ? OR site LIKE ? OR paragraphs LIKE ? OR keywords LIKE ?"
                " OR id IN (SELECT article_id FROM notes WHERE text LIKE ?))")
        args += [like, like, like, like, like]
    if keyword:
        sql += " AND keywords LIKE ?"
        args.append(f'%"{keyword}"%')
    if favourites:
        sql += " AND favourite=1"
    if unheard:  # not listened to the end (within 10 seconds, as on the cards)
        sql += " AND NOT (position IS NOT NULL AND duration IS NOT NULL AND position >= duration - 10)"
    if when in WHEN:  # when it was added: within the last n months, or before that
        cutoff = time.time() - WHEN[when][1] * 30.44 * 86400
        sql += " AND added_at < ?" if WHEN[when][2] else " AND added_at >= ?"
        args.append(cutoff)
    sql += " ORDER BY COALESCE(sort_key, added_at) DESC, added_at DESC LIMIT ?" if ordered else " ORDER BY added_at DESC LIMIT ?"
    args.append(limit)
    with db() as c:
        return [to_dict(r) for r in c.execute(sql, args).fetchall()]


def set_order(ids: list[str]) -> None:
    """Save the owner's order for these articles, top first. The keys stay at or
    below the highest one they already had, so articles added later (whose key
    is the time they were added) still arrive at the top."""
    if not ids:
        return
    with db() as c:
        marks = ",".join("?" * len(ids))
        top = c.execute(f"SELECT MAX(COALESCE(sort_key, added_at)) FROM articles WHERE id IN ({marks})", ids).fetchone()[0]
        if top is None:
            return
        c.executemany("UPDATE articles SET sort_key=? WHERE id=?",
                      [(top - i * 0.001, article_id) for i, article_id in enumerate(ids)])


def all_keywords() -> list[tuple[str, int]]:
    """Every tag with how many articles use it. Tags match regardless of
    capitals ("openai" and "OpenAI" are one tag), shown in their usual form."""
    counts: dict[str, int] = {}
    forms: dict[str, dict[str, int]] = {}
    with db() as c:
        for row in c.execute("SELECT keywords FROM articles WHERE status='ready'"):
            for k in json.loads(row["keywords"] or "[]"):
                counts[k.lower()] = counts.get(k.lower(), 0) + 1
                forms.setdefault(k.lower(), {}).setdefault(k, 0)
                forms[k.lower()][k] += 1
    shown = {key: max(f, key=f.get) for key, f in forms.items()}
    return sorted(((shown[k], n) for k, n in counts.items()), key=lambda kv: (-kv[1], kv[0].lower()))


def pending_ids() -> list[str]:
    with db() as c:
        rows = c.execute(
            "SELECT id FROM articles WHERE status IN ('queued','processing') AND helper_token IS NULL"
            " ORDER BY added_at"
        ).fetchall()
        return [r["id"] for r in rows]


def stale_helper_ids(cutoff: float) -> list[str]:
    """Articles a helper took but hasn't reported on since cutoff."""
    with db() as c:
        rows = c.execute(
            "SELECT id FROM articles WHERE helper_token IS NOT NULL AND (helper_at IS NULL OR helper_at < ?)",
            (cutoff,),
        ).fetchall()
        return [r["id"] for r in rows]


# ---------- timestamped notes ----------

def _sentence_at(article: dict, at: float) -> str:
    """The sentence being read at a given moment, to show alongside a note."""
    found = None
    for seg in article.get("segments") or []:
        if seg["start"] <= at + 0.05:
            found = seg
        else:
            break
    if not found or found["p"] < 0:
        return ""
    return article["paragraphs"][found["p"]][found["s"]]


def notes_for(article: dict) -> list[dict]:
    with db() as c:
        rows = c.execute(
            "SELECT id, at, text, created_at FROM notes WHERE article_id=? ORDER BY at, id", (article["id"],)
        ).fetchall()
    return [{**dict(r), "quote": _sentence_at(article, r["at"])} for r in rows]


def add_note(article: dict, at: float, text: str) -> dict:
    with db() as c:
        cur = c.execute(
            "INSERT INTO notes(article_id, at, text, created_at) VALUES(?, ?, ?, ?)",
            (article["id"], at, text, time.time()),
        )
        note_id = cur.lastrowid
    return {"id": note_id, "at": at, "text": text, "quote": _sentence_at(article, at)}


def update_note(article_id: str, note_id: int, text: str) -> bool:
    with db() as c:
        cur = c.execute(
            "UPDATE notes SET text=?, updated_at=? WHERE id=? AND article_id=?",
            (text, time.time(), note_id, article_id),
        )
        return cur.rowcount > 0


def retime_notes(article_id: str, move) -> None:
    """Move every note on an article to a new time (after its audio is remade)."""
    with db() as c:
        for r in c.execute("SELECT id, at FROM notes WHERE article_id=?", (article_id,)).fetchall():
            c.execute("UPDATE notes SET at=? WHERE id=?", (move(r["at"]), r["id"]))


def delete_note(article_id: str, note_id: int) -> bool:
    with db() as c:
        return c.execute("DELETE FROM notes WHERE id=? AND article_id=?", (note_id, article_id)).rowcount > 0
