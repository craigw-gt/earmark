"""Picking tags (keywords) for articles.

Each article gets up to 6 tags of two kinds:
- topics from the owner's own list (Feed > Tag topics), matched by meaning
  using a small embedding model, so an article can be about "usability
  testing" without using those words;
- specific tags that pin the article down: names of companies, products and
  people (full names only), tags already used in the library, and a few key
  phrases, all checked against rules (no numbers, time spans, verbs or word
  fragments).

Both models are free, run offline on the server and load on first use:
spaCy's small English model (names and parts of speech) and BAAI's
bge-small embedding model, via fastembed. Each article's text is stored as a
few embedding vectors, so checking a new topic against the whole library is
quick."""
import collections
import json
import logging
import queue
import re
import threading

import numpy as np
from wordfreq import zipf_frequency

from . import config, db, extract, names

log = logging.getLogger("earmark.tags")

MAX_TAGS = 6
MAX_TOPICS = 3
MAX_NAMES = 3
CHUNK_CHARS = 700        # article text is embedded in pieces about this long
STRONG = 0.68            # topic score that counts as a match
POSSIBLE = 0.62          # ...worth showing, unticked, when applying a topic
NEAR_BEST = 0.06         # a topic must also be this close to the article's best topic
QUERY = "Represent this sentence for searching relevant passages: "

DEFAULT_TOPICS = [  # a starting list for a product designer; edit it under Feed
    "user research", "usability testing", "prototyping", "design systems", "interaction design",
    "accessibility", "product strategy", "problem definition", "discovery", "design leadership",
    "design careers", "AI in design", "product management", "startups", "AI industry",
]

# Names that are too general to be useful tags on their own
GENERIC_NAMES = {"ai", "ml", "llm", "llms", "gpu", "gpus", "cpu", "ipo", "ceo", "cto", "cfo", "cpo", "coo", "apm",
                 "pm", "api", "apis", "ux", "ui", "saas", "b2b", "b2c", "vc", "vcs", "us", "uk", "eu", "the"}
NAME_LABELS = {"ORG", "PRODUCT", "PERSON", "WORK_OF_ART", "EVENT", "LAW"}  # not places
NOT_TOPICAL = {"DATE", "TIME", "MONEY", "QUANTITY", "CARDINAL", "PERCENT", "ORDINAL"}
APOSTROPHE = str.maketrans({"’": "'", "‘": "'"})

_lock = threading.RLock()
_nlp = None
_embedder = None


def _spacy():
    global _nlp
    with _lock:
        if _nlp is None:
            import spacy
            _nlp = spacy.load("en_core_web_sm", disable=["lemmatizer"])
            _nlp.max_length = 2_000_000
        return _nlp


def _embed(texts: list[str]) -> np.ndarray:
    global _embedder
    with _lock:
        if _embedder is None:
            from fastembed import TextEmbedding
            _embedder = TextEmbedding("BAAI/bge-small-en-v1.5", cache_dir=str(config.MODEL_DIR / "embed"), threads=2)
        return np.array(list(_embedder.embed(texts)), dtype=np.float32)


# ---------- the owner's topic list ----------

def topics() -> list[dict]:
    """[{name, applied}]: applied means older articles have been checked for it."""
    raw = db.get_setting("tag_topics")
    if raw:
        return json.loads(raw)
    has_articles = any(a["status"] == "ready" for a in db.search(limit=1))
    items = [{"name": t, "applied": not has_articles} for t in DEFAULT_TOPICS]
    save_topics(items)
    return items


def save_topics(items: list[dict]) -> None:
    db.put_setting("tag_topics", json.dumps(items))


def clean_name(name: str) -> str:
    return " ".join(str(name).split())[:40]


_topic_vectors: dict[str, np.ndarray] = {}


def _topic_vector(name: str) -> np.ndarray:
    if name not in _topic_vectors:
        _topic_vectors[name] = _embed([QUERY + name])[0]
    return _topic_vectors[name]


# ---------- article text as vectors ----------

def chunks(article: dict) -> list[str]:
    out, cur = [], []
    for para in article["paragraphs"]:
        cur.append(" ".join(para))
        if sum(len(x) for x in cur) >= CHUNK_CHARS:
            out.append(" ".join(cur)); cur = []
    if cur:
        out.append(" ".join(cur))
    if not out:
        out = [""]
    out[0] = f"{article.get('title') or ''}. {out[0]}".strip()
    return [c.translate(APOSTROPHE) for c in out]


def vectors(article: dict) -> np.ndarray:
    """The article's stored vectors, made and saved now if missing."""
    blob = article.get("vectors")
    if blob:
        return np.frombuffer(blob, dtype=np.float16).astype(np.float32).reshape(-1, 384)
    v = _embed(chunks(article))
    db.update(article["id"], vectors=v.astype(np.float16).tobytes())
    return v


def _mentions(name: str, text_lower: str) -> int:
    return len(re.findall(rf"(?<![\w-]){re.escape(name.lower())}(?![\w-])", text_lower))


def topic_score(name: str, vecs: np.ndarray, text_lower: str) -> float:
    """How well a topic fits an article: the mean of its two best-matching
    pieces. Naming the topic outright at least twice also counts as a match."""
    sims = vecs @ _topic_vector(name)
    score = float(np.sort(sims)[-2:].mean())
    if _mentions(name, text_lower) >= 2:
        score = max(score, STRONG + 0.02)
    return score


def best_passage(name: str, article: dict, vecs: np.ndarray) -> str:
    """The sentence that best shows why a topic matched, to show the owner."""
    best = int(np.argmax(vecs @ _topic_vector(name)))
    sentences = re.split(r"(?<=[.!?])\s+", chunks(article)[best])
    title = f"{article.get('title') or ''}.".translate(APOSTROPHE)
    sentences = [s for s in sentences if 25 <= len(s) <= 400 and s != title] or sentences
    sv = _embed(sentences)
    return sentences[int(np.argmax(sv @ _topic_vector(name)))]


# ---------- choosing tags ----------

def _text(article: dict) -> str:
    return " ".join(" ".join(p) for p in article["paragraphs"]).translate(APOSTROPHE)


def _strip_possessive(t: str) -> str:
    t = re.sub(r"'s?$", "", t.strip(" '\"“”‘’.,:;()")).strip()
    return re.sub(r"^(the|a|an) ", "", t, flags=re.I)


def _names(doc, title: str, text: str) -> list[str]:
    """Companies, products and people mentioned at least twice (or in the
    title), most mentioned first. People only by full name."""
    ents = []
    full_names: dict[str, str] = {}  # surname -> full name
    for e in doc.ents:
        if e.label_ not in NAME_LABELS:
            continue
        t = _strip_possessive(e.text)
        words = t.split()
        if not t or len(t) < 2 or len(words) > 4 or any(ch.isdigit() for ch in t):
            continue
        if e.label_ == "PERSON" and len(words) >= 2:
            full_names[words[-1].lower()] = t
        ents.append((t, e.label_))
    # A lone word taken for a person is a surname if a first name ever comes
    # before it ("CPO Tomer Cohen"). Otherwise it's probably a company or
    # product that spaCy has mislabelled ("Anthropic"), so it's kept as one.
    for t, label in ents:
        if label == "PERSON" and len(t.split()) == 1 and t.lower() not in full_names:
            for first in re.findall(rf"\b([A-Z][a-z]+) {re.escape(t)}\b", text):
                if first.lower() in names.MALE or first.lower() in names.FEMALE or zipf_frequency(first.lower(), "en") < 3.5:
                    full_names[t.lower()] = f"{first} {t}"
                    break
    counts: collections.Counter = collections.Counter()
    forms: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for t, label in ents:
        if label == "PERSON" and len(t.split()) == 1 and t.lower() in full_names and t.lower() not in GENERIC_NAMES:
            t = full_names[t.lower()]  # "Cohen" counts towards "Tomer Cohen"
        counts[t.lower()] += 1
        forms[t.lower()][t] += 1
    title_l = title.lower()
    out = []
    for key, n in counts.most_common():
        form = forms[key].most_common(1)[0][0]
        if key in GENERIC_NAMES or n < 2:
            continue
        if len(form.split()) == 1 and (key in names.MALE or key in names.FEMALE):
            continue  # a first name on its own says nothing
        if len(form.split()) == 1:
            # An ordinary word that's sometimes capitalised ("Fidelity", "Coding")
            # is mostly written in lower case; real names almost never are.
            lower = len(re.findall(rf"(?<![\w-]){re.escape(key)}(?![\w-])", text))
            capital = len(re.findall(rf"(?<![\w-]){re.escape(form)}(?![\w-])", text)) if form != key else 0
            if form.islower() or lower > capital:
                continue
        out.append(form)
    return out


def _good_phrase(phrase: str, doc) -> bool:
    """A key phrase passes if, where it appears, it's nouns (with adjectives
    before them), not numbers, dates, amounts, verbs or word fragments."""
    words = phrase.split()
    n = len(words)
    toks = [t for t in doc]
    for i in range(len(toks) - n + 1):
        if [t.lower_ for t in toks[i:i + n]] != words:
            continue
        span = toks[i:i + n]
        if any(t.ent_type_ in NOT_TOPICAL or t.like_num or t.pos_ not in ("NOUN", "PROPN", "ADJ") for t in span):
            return False
        if span[-1].pos_ not in ("NOUN", "PROPN"):
            return False
        if any(t.ent_type_ == "PERSON" for t in span):
            return False  # names are handled separately, by full name
        return True
    return False


def suggest(article: dict, vecs: np.ndarray, library_tags: list[str] | None = None) -> list[str]:
    """Tags for one article: topics from the owner's list, then names, then
    existing library tags it mentions, then key phrases to make up at least 3."""
    text = _text(article)
    text_lower = text.lower()
    title = (article.get("title") or "").translate(APOSTROPHE)
    removed = {t.lower() for t in json.loads(article.get("tags_removed") or "[]")}
    removed |= {t.lower() for t in inactive()}  # turned off library-wide
    picked: list[str] = []

    def add(tag: str) -> bool:
        k = tag.lower()
        if k in removed or len(picked) >= MAX_TAGS:
            return False
        if any(k == p.lower() or k in p.lower().split() or p.lower() in k.split() for p in picked):
            return False
        picked.append(tag)
        return True

    # 1. topics from the owner's list
    scored = sorted(((topic_score(t["name"], vecs, text_lower), t["name"]) for t in topics()), reverse=True)
    if scored:
        best = scored[0][0]
        for score, name in scored[:MAX_TOPICS]:
            if score >= STRONG and score >= best - NEAR_BEST:
                add(name)

    # 2. names
    doc = _spacy()(f"{title}. {text}")
    for name in _names(doc, title, f"{title}. {text}")[:MAX_NAMES]:
        add(name)

    # 3. tags already in the library that this article mentions twice or more
    for tag in library_tags or []:
        if len(picked) >= 5:
            break
        if tag.lower() not in {t["name"].lower() for t in topics()} and _mentions(tag, text_lower) >= 2:
            add(tag)

    # 4. key phrases, only to make up at least 3 tags
    if len(picked) < 3:
        for phrase in extract.suggest_keywords(title, article["paragraphs"], limit=12):
            if len(picked) >= 3:
                break
            if _mentions(phrase, text_lower) >= 2 and _good_phrase(phrase, doc):
                add(phrase)
    return picked


def library_tags(exclude_id: str | None = None) -> list[str]:
    return [k for k, _ in db.all_keywords()]


def tag_article(article_id: str) -> list[str] | None:
    """Make vectors and tags for an article and save them. Tags added by hand
    (anything not picked automatically last time) are kept."""
    article = db.get(article_id)
    if not article or not article["paragraphs"]:
        return None
    with _lock:
        vecs = vectors({**article, "vectors": None})
        new = suggest(article, vecs, library_tags())
    auto_before = {t.lower() for t in json.loads(article.get("tags_auto") or "[]")}
    by_hand = [t for t in article["keywords"] if article.get("tags_auto") is not None and t.lower() not in auto_before]
    one = lambda t: re.sub(r"s$", "", t.lower())  # "portfolio" and "portfolios" are one tag
    new = [t for t in new if one(t) not in {one(h) for h in by_hand}]
    merged = new + by_hand
    db.update(article_id, keywords=merged, tags_auto=json.dumps(new))
    log.info("tags for %s: %s", article_id, merged)
    return merged


# ---------- summary ----------
# The summary is made of the article's own sentences: the ones closest in
# meaning to the article as a whole, with a nudge towards the opening (where
# writers usually say what a piece is about), and none that repeat each other.
# It's free and offline; writing new sentences would need a paid model.

LEADS_BACK = re.compile(r"^(this|that|these|those|it|its|he|she|they|them|his|her|their|but|and|so|or|also|then|yet|however|still|here|there)\b", re.I)
SUMMARY_CHARS = 460


def _complete(doc) -> bool:
    """A whole sentence that stands on its own: a subject and a main verb."""
    root = [t for t in doc if t.dep_ == "ROOT"]
    return (bool(root) and root[0].pos_ in ("VERB", "AUX")
            and any(t.dep_ in ("nsubj", "nsubjpass", "expl") for t in doc))


def summarise(article_id: str) -> list[list[int]] | None:
    article = db.get(article_id)
    if not article or not article["paragraphs"]:
        return None
    sents = [(p, s, t.strip()) for p, para in enumerate(article["paragraphs"]) for s, t in enumerate(para)]
    total = len(sents)
    cands = [(i, p, s, t) for i, (p, s, t) in enumerate(sents)
             if 60 <= len(t) <= 260 and 9 <= len(t.split()) <= 45
             and re.match(r"^[\"\u201c\u2018']?[A-Z0-9]", t) and t[-1] in '.!"\u201d\u2019)'
             and sum(ch.isalpha() for ch in t) > len(t) * 0.6
             and not re.match(r"^(\S+\s+){0,3}\S+:\s", t)][:220]      # "Best applied to: ..." is a label
    if cands:
        with _lock:
            nlp = _spacy()
            docs = list(nlp.pipe([t for _, _, _, t in cands]))
        cands = [c for c, d in zip(cands, docs) if _complete(d)]
    if not cands:
        db.update(article_id, summary="[]")
        return []
    with _lock:
        emb = _embed([t.translate(APOSTROPHE) for _, _, _, t in cands])
        title = _embed([QUERY + (article.get("title") or "")])[0]
    centre = emb.mean(axis=0)
    centre /= np.linalg.norm(centre) or 1
    score = 0.6 * (emb @ centre) + 0.4 * (emb @ title)
    for k, (i, _, _, t) in enumerate(cands):
        score[k] += 0.05 * (1 - i / max(total, 1))      # the opening sets the scene
        if LEADS_BACK.match(t):
            score[k] -= 0.05                              # leans on a sentence we won't show
    want = 1 if total < 12 else 2 if total < 40 else 3
    chosen: list[int] = []
    used = 0
    while len(chosen) < want:
        best, best_k = -9.0, None
        for k in range(len(cands)):
            if k in chosen:
                continue
            overlap = max((float(emb[k] @ emb[j]) for j in chosen), default=0.0)
            value = score[k] - 0.6 * max(0.0, overlap - 0.5)
            if value > best:
                best, best_k = value, k
        if best_k is None or (chosen and used + len(cands[best_k][3]) > SUMMARY_CHARS):
            break
        chosen.append(best_k)
        used += len(cands[best_k][3])
    picked = sorted([[cands[k][1], cands[k][2]] for k in chosen])
    db.update(article_id, summary=json.dumps(picked))
    log.info("summary for %s: %s", article_id, [article["paragraphs"][p][s][:60] for p, s in picked])
    return picked


def summarise_missing() -> None:
    """Queue every voiced article that has no summary yet (articles from before summaries)."""
    with db.db() as c:
        ids = [r[0] for r in c.execute("SELECT id FROM articles WHERE status='ready' AND summary IS NULL ORDER BY added_at DESC")]
    for i in ids:
        _later(("summary", i))


# ---------- background tagging ----------

_queue: "queue.Queue[str]" = queue.Queue()
_started = threading.Event()


def _run() -> None:
    while True:
        job = _queue.get()
        kind, article_id = job if isinstance(job, tuple) else ("tag", job)
        try:
            if kind == "tag":
                tag_article(article_id)
            summarise(article_id)
        except Exception:
            log.exception("%s for %s failed", kind, article_id)


def _later(job) -> None:
    if not _started.is_set():
        _started.set()
        threading.Thread(target=_run, name="earmark-tags", daemon=True).start()
    _queue.put(job)


def tag_later(article_id: str) -> None:
    """Tag and summarise an article in the background."""
    _later(("tag", article_id))


# ---------- titles for pasted text ----------
# Pasted text has no headline, so make one from the text itself: the short
# sentence (or opening clause) closest in meaning to the whole piece, with a
# nudge towards the opening, where posts usually put their hook. Like the
# summary, it's the writer's own words, picked offline for free.

def _tidy_title(t: str) -> str:
    from .tts import spoken
    t = spoken(t).strip(" -–:;,")
    lead = re.match(r"^[^:]{1,22}:\s+(.+)$", t)   # "Hot take: ..." -> the take itself
    if lead and len(lead.group(1).split()) >= 4:
        t = lead.group(1)
    t = re.sub(r"[.:;,]+$", "", t)
    return t[:1].upper() + t[1:]


def make_title(article: dict) -> str | None:
    paras = article.get("paragraphs") or []
    cands: list[tuple[int, str]] = []
    order = 0
    for para in paras:
        for sent in para:
            words = sent.split()
            if 3 <= len(words) <= 14:
                cands.append((order, sent))
            elif len(words) > 14:
                clause = re.split(r"(?<=\w)[,;:\u2013\u2014](?=\s)|\s[-\u2013\u2014]\s", sent)[0]
                if 4 <= len(clause.split()) <= 14:
                    cands.append((order, clause))
            order += 1
    cands = [(i, t) for i, t in cands if sum(ch.isalpha() for ch in t) > len(t) * 0.6]
    if not cands:
        first = " ".join(paras[0]) if paras and paras[0] else ""
        words = first.split()
        return _tidy_title(" ".join(words[:10]) + ("…" if len(words) > 10 else "")) if words else None
    everything = [t for para in paras for t in para][:200]
    with _lock:
        whole = _embed([t.translate(APOSTROPHE) for t in everything])
        emb = _embed([t.translate(APOSTROPHE) for _, t in cands])
    centre = whole.mean(axis=0)
    centre /= np.linalg.norm(centre) or 1
    total = max(order, 1)
    # The words the piece keeps coming back to (portfolio, portfolios...)
    from wordfreq import zipf_frequency
    counts: dict[str, int] = {}
    for t in everything:
        for w in re.findall(r"[a-z]{4,}", t.lower()):
            stem = w[:-1] if w.endswith("s") else w
            if zipf_frequency(w, "en") < 5.2:
                counts[stem] = counts.get(stem, 0) + 1
    key = {w for w, n in sorted(counts.items(), key=lambda x: -x[1])[:3] if n >= 2}
    best, best_t = -9.0, None
    for k, (i, t) in enumerate(cands):
        score = float(emb[k] @ centre) + 0.08 * (1 - i / total)  # the hook usually comes first
        if i == 0:
            score += 0.04
        if LEADS_BACK.match(t):
            score -= 0.06       # "This is why..." leans on what came before
        if key & {(w[:-1] if w.endswith("s") else w) for w in re.findall(r"[a-z]{4,}", t.lower())}:
            score += 0.05       # mentions what the piece keeps coming back to
        if len(t.split()) <= 4:
            score -= 0.03       # very short lines rarely say what it's about
        if score > best:
            best, best_t = score, t
    return _tidy_title(best_t)


# ---------- inactive tags ----------
# Tags the owner has turned off for the whole library (Feed → Tags in your
# library → Inactive). Automatic tagging never gives them to any article.
# Reactivating one re-indexes it: it's added to every article it fits.

def inactive() -> list[str]:
    """Inactive tags, most recently turned off first."""
    raw = db.get_setting("tags_inactive")
    if not raw:
        return _seed_inactive()
    return json.loads(raw)


def _save_inactive(names: list[str]) -> None:
    db.put_setting("tags_inactive", json.dumps(names))


def _seed_inactive() -> list[str]:
    """First run: before this list existed, removing a tag only blocked it on
    the articles it was on. Tags removed like that, and now on no article,
    start out inactive, and the block moves from those articles to the list."""
    articles = db.search(limit=100000)
    on = {k.lower() for a in articles for k in a["keywords"]}
    topic_names = {t["name"].lower() for t in topics()}
    found: dict[str, str] = {}
    for a in articles:
        for t in json.loads(a.get("tags_removed") or "[]"):
            if t.lower() not in on and t.lower() not in topic_names:
                found.setdefault(t.lower(), t)
    for a in articles:
        kept = [t for t in json.loads(a.get("tags_removed") or "[]") if t.lower() not in found]
        if len(kept) != len(json.loads(a.get("tags_removed") or "[]")):
            db.update(a["id"], tags_removed=json.dumps(kept))
    names = sorted(found.values(), key=str.lower)
    _save_inactive(names)
    return names


def deactivate(name: str) -> int:
    """Take a tag off every article and turn it off for the library. Returns
    how many articles had it."""
    gone = name.lower()
    count = 0
    for a in db.search(limit=100000):
        if gone in [k.lower() for k in a["keywords"]]:
            db.update(a["id"], keywords=[k for k in a["keywords"] if k.lower() != gone])
            count += 1
    _save_inactive([name] + [t for t in inactive() if t.lower() != gone])
    return count


def reactivate_quietly(names: list[str]) -> None:
    """Tags given to an article by hand come off the inactive list (no
    re-indexing: the owner is choosing where they go)."""
    wanted = {n.lower() for n in names}
    now = inactive()
    if any(t.lower() in wanted for t in now):
        _save_inactive([t for t in now if t.lower() not in wanted])


def reactivate(name: str) -> int:
    """Turn a tag back on and add it to every ready article it fits: by
    meaning for a topic from the owner's list, otherwise where the article
    mentions it at least twice. Articles it was removed from by hand are left
    alone. Returns how many articles it was added to."""
    key = name.lower()
    now = inactive()
    name = next((t for t in now if t.lower() == key), name)
    _save_inactive([t for t in now if t.lower() != key])
    is_topic = key in {t["name"].lower() for t in topics()}
    added = 0
    with _lock:
        for a in db.search(limit=100000):
            if a["status"] != "ready" or not a["paragraphs"]:
                continue
            if key in {k.lower() for k in a["keywords"]}:
                continue
            if key in {t.lower() for t in json.loads(a.get("tags_removed") or "[]")}:
                continue
            text_lower = _text(a).lower()
            if is_topic:
                fits = topic_score(name, vectors(db.get(a["id"])), text_lower) >= STRONG
            else:
                fits = _mentions(name, text_lower) >= 2
            if fits:
                db.update(a["id"], keywords=a["keywords"] + [name])
                added += 1
    return added


# ---------- applying a topic to older articles ----------

def matches(name: str) -> list[dict]:
    """Ready articles a topic fits, strongest first, for the owner to confirm.
    Leaves out ones already tagged with it, or where it was removed by hand."""
    out = []
    with _lock:
        for a in db.search(limit=100000):
            if a["status"] != "ready" or not a["paragraphs"]:
                continue
            if name.lower() in {k.lower() for k in a["keywords"]}:
                continue
            if name.lower() in {t.lower() for t in json.loads(a.get("tags_removed") or "[]")}:
                continue
            full = db.get(a["id"])  # search() rows don't carry vectors
            vecs = vectors(full)
            score = topic_score(name, vecs, _text(full).lower())
            if score >= POSSIBLE:
                out.append({"id": a["id"], "title": a["title"], "site": a["site"], "score": score,
                            "strong": score >= STRONG, "passage": best_passage(name, full, vecs)})
    return sorted(out, key=lambda m: -m["score"])
