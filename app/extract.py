"""Fetch a web page, keep the article, drop adverts and clutter, suggest keywords."""
import re
from urllib.parse import urlparse

import httpx
import trafilatura
import yake
from wordfreq import zipf_frequency

HEADERS = {
    # A normal desktop browser identity: some sites refuse unknown clients.
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/130.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml",
    "Accept-Language": "en-GB,en;q=0.9",
}

URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)

# Split after . ! ? (optionally followed by a closing quote/bracket) and a space
# before a capital, digit or opening quote. Avoids most "Mr. Smith" style breaks.
SENTENCE_RE = re.compile(r"(?<=[.!?])[\"'”’)\]]?\s+(?=[\"'“‘(\[]?[A-Z0-9])")
ABBREVIATIONS = ("Mr.", "Mrs.", "Ms.", "Dr.", "Prof.", "St.", "Sr.", "Jr.", "vs.", "e.g.", "i.e.", "etc.", "No.")


class ExtractError(Exception):
    pass


def find_urls(text: str) -> list[str]:
    """Every distinct link in a block of text, in the order pasted."""
    seen, out = set(), []
    for m in URL_RE.finditer(text or ""):
        u = m.group(0).rstrip(".,);]")
        if u not in seen:
            seen.add(u); out.append(u)
    return out


def find_url(text: str) -> str | None:
    """Pull the first link out of whatever Android's share sheet sent us."""
    m = URL_RE.search(text or "")
    return m.group(0).rstrip(".,);]") if m else None


# ---------- pasted text (a LinkedIn post, say) rather than a link ----------

TEXT_WORDS = 30  # this many words left once the links are taken out counts as text
BARE_LINK_RE = re.compile(r"\b(?:www\.|lnkd\.in/|bit\.ly/)\S+", re.I)
HASHTAG_RE = re.compile(r"(?:\bhashtag)?#([A-Za-z][\w-]*)")
NOISE_RE = re.compile(r"^(?:…|\.\.\.)?\s*(?:see more|more|see translation|show translation|like|comment|repost|send|share|follow|edited)$", re.I)
BULLET_RE = re.compile(r"^[\s•·▪▫◦‣⁃\-–*>→➡️✅✔️☑️👉🔹🔸📌⭐️]+")


def _words_without_links(text: str) -> int:
    text = BARE_LINK_RE.sub(" ", URL_RE.sub(" ", text or ""))
    return len(re.findall(r"[A-Za-z0-9’']+", text))


def paste_kind(text: str) -> str:
    """'text' when what was pasted is mostly writing (30 words or more once
    any links are taken out), 'links' when it has links and little else, and
    '' when it's neither."""
    if _words_without_links(text) >= TEXT_WORDS:
        return "text"
    return "links" if find_urls(text) else ""


def _hashtag_words(tag: str) -> str:
    """#UserResearch -> "user research"; #AI -> "AI"; #design_systems -> "design systems"."""
    tag = tag.replace("_", " ").replace("-", " ")
    # Split before a capitalised word (UserResearch, UXDesign), not before a
    # run of capitals (OpenAI), and keep names with capitals inside (iOS).
    tag = re.sub(r"(?<=[a-z0-9])(?=[A-Z][a-z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", tag)

    def form(w: str) -> str:
        if (w.isupper() and len(w) > 1) or any(c.isupper() for c in w[1:]):
            return w
        return w.lower()
    return " ".join(form(w) for w in tag.split())


def pasted(text: str) -> dict:
    """Turn pasted writing into an article: one paragraph per line (posts use
    lots of short lines), without links, leftover buttons ("…see more") or
    hashtag blocks. Hashtags come back separately, to become tags."""
    text = (text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    hashtags: list[str] = []

    def keep_tag(m) -> str:
        words = _hashtag_words(m.group(1))
        if words.lower() not in {h.lower() for h in hashtags}:
            hashtags.append(words)
        return words

    paragraphs = []
    for line in text.split("\n"):
        had_link = bool(URL_RE.search(line) or BARE_LINK_RE.search(line))
        line = BARE_LINK_RE.sub(" ", URL_RE.sub(" ", line))
        if HASHTAG_RE.sub("", line).strip(" ,.·|") == "" and HASHTAG_RE.search(line):
            for m in HASHTAG_RE.finditer(line):  # a line of nothing but hashtags: tags only
                keep_tag(m)
            continue
        line = HASHTAG_RE.sub(keep_tag, line)
        line = BULLET_RE.sub("", line)
        line = re.sub(r"\s+", " ", line).strip()
        if not re.search(r"[A-Za-z0-9]", line) or NOISE_RE.match(line):
            continue
        if had_link and line.endswith(":") and len(line.split()) <= 8:
            continue  # "Read the full guide:" pointed at the link we took out
        sentences = split_sentences(line)
        if sentences:
            paragraphs.append(sentences)
    words = sum(len(s.split()) for p in paragraphs for s in p)
    return {"paragraphs": paragraphs, "hashtags": hashtags, "word_count": words}


def fetch(url: str) -> str:
    try:
        with httpx.Client(headers=HEADERS, follow_redirects=True, timeout=25) as client:
            r = client.get(url)
    except httpx.HTTPError as e:
        raise ExtractError(f"Couldn't reach the site ({e.__class__.__name__}).") from e
    if r.status_code in (401, 402, 403):
        raise ExtractError(f"The site refused access (HTTP {r.status_code}). It may be paywalled or block automated readers.")
    if r.status_code >= 400:
        raise ExtractError(f"The site returned an error (HTTP {r.status_code}).")
    if "html" not in r.headers.get("content-type", "html"):
        raise ExtractError("That link isn't a web page.")
    return r.text


def split_sentences(paragraph: str) -> list[str]:
    parts = SENTENCE_RE.split(paragraph)
    out: list[str] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if out and out[-1].endswith(ABBREVIATIONS):
            out[-1] = f"{out[-1]} {part}"
        else:
            out.append(part)
    return out


def extract(html: str, url: str) -> dict:
    text = trafilatura.extract(
        html,
        url=url,
        output_format="txt",
        include_comments=False,
        include_tables=False,
        include_images=False,
        include_links=False,
        favor_precision=True,
        deduplicate=True,
    )
    if not text or len(text.split()) < 80:
        raise ExtractError("Couldn't find an article on that page. It may be paywalled, mostly video, or built in a way readers can't parse.")

    meta = trafilatura.extract_metadata(html, default_url=url)
    paragraphs = []
    for block in text.split("\n"):
        block = re.sub(r"\s+", " ", block).strip()
        if len(block) < 2:
            continue
        sentences = split_sentences(block)
        if sentences:
            paragraphs.append(sentences)

    title = (meta.title if meta and meta.title else None) or "Untitled article"
    # Many pages repeat the headline as the first line of the body; the intro
    # already reads the title, so don't read it twice.
    norm = lambda s: re.sub(r"\W+", " ", s).strip().lower()
    if paragraphs and norm(" ".join(paragraphs[0])) == norm(title):
        paragraphs = paragraphs[1:]

    site = (meta.sitename if meta and meta.sitename else None) or urlparse(url).netloc.removeprefix("www.")
    words = sum(len(s.split()) for p in paragraphs for s in p)
    return {
        "title": title,
        "author": meta.author if meta and meta.author else None,
        "site": site,
        "published": meta.date if meta and meta.date else None,
        "paragraphs": paragraphs,
        "word_count": words,
    }


def _too_generic(phrase: str, title_words: set[str]) -> bool:
    """Drop everyday words ('people', 'matters'). zipf_frequency is how common
    a word is in English: about 6 for 'people', 3 for 'pensioners'.
    Single words must be fairly uncommon; phrases need at least one word
    that is, or a word from the headline."""
    words = phrase.split()
    if len(words) == 1:
        return zipf_frequency(words[0], "en") > 4.5
    return not any(zipf_frequency(w, "en") < 4.9 or w in title_words for w in words if zipf_frequency(w, "en") < 5.5)


APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "ʼ": "'"})
# Bits of words left over when contractions ("don't", "we've") are split up
FRAGMENTS = re.compile(r"(^|\s)('|n't|'s|'re|'ve|'ll|'d|'m|s|t|ve|ll|re)(\s|$)")


def suggest_keywords(title: str, paragraphs: list[list[str]], limit: int = 6) -> list[str]:
    # Curly apostrophes become straight ones, so "don’t" stays one word
    title = title.translate(APOSTROPHES)
    body = " ".join(" ".join(p) for p in paragraphs).translate(APOSTROPHES)
    text = f"{title}. {title}. {body}"  # weight the title
    title_words = {w.strip(".,:;!?'\"").lower() for w in title.split()}
    extractor = yake.KeywordExtractor(lan="en", n=2, dedupLim=0.7, top=limit * 5)
    picked: list[str] = []
    for phrase, _score in extractor.extract_keywords(text):
        k = phrase.lower().strip()
        if len(k) < 3 or k.isdigit() or FRAGMENTS.search(k) or k.startswith("'") or _too_generic(k, title_words):
            continue
        if any(k in p or p in k for p in picked):
            continue
        picked.append(k)
        if len(picked) == limit:
            break
    return picked
