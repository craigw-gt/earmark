"""Fill a local database with sample articles, so the UI can be previewed
without voicing anything. Run from the project folder:

    .venv/bin/python -m scripts.seed_demo

It only adds articles marked "sample", and running it again replaces them.
There is no audio, so the player won't play, but every page renders.
"""
import json
import re
import time

from app import db

SAMPLES = [
    {
        "title": "Why cities are planting forests the size of tennis courts",
        "site": "The Green Ledger", "author": "Ana Ruiz", "published": "2026-11-20",
        "keywords": ["urban forests", "biodiversity", "climate"], "favourite": 1,
        "paragraphs": [
            "Tiny forests are appearing on verges, school grounds and old car parks. Each one is about the size of a tennis court. They are planted densely, with dozens of native species packed together.",
            "Supporters say they grow quickly and draw in insects and birds within a couple of years. Critics point out that a small patch of trees can't replace a large, connected woodland.",
            "Both sides agree on one thing. A forest that people can walk past every day changes how they think about the place they live.",
        ],
        "notes": [(14.0, "Look up which council started this locally."), (40.0, "Good counterpoint for the newsletter.")],
    },
    {
        "title": "The quiet return of the paper map",
        "site": "Wayfinder", "author": "Tom Hale", "published": "2026-11-12",
        "keywords": ["maps", "design", "navigation"], "favourite": 0,
        "paragraphs": [
            "Sales of folded paper maps have risen for the third year running. Walkers say they like seeing the whole area at once, rather than a small blue dot.",
            "Cartographers have responded with clearer type, stronger contour colours and tougher paper. Some maps now fold so that the most used section sits on the outside.",
        ],
        "notes": [],
    },
    {
        "title": "What a bakery taught me about queues",
        "site": "Small Systems", "author": "Priya Shah", "published": "2026-10-30",
        "keywords": ["queues", "service design", "operations"], "favourite": 1,
        "paragraphs": [
            "Every Saturday the queue at our local bakery stretches around the corner. Nobody seems to mind, and I wanted to know why.",
            "The answer is visibility. You can see the bread coming out of the oven, the staff moving quickly and the shelves filling up. Waiting feels like progress.",
            "Software teams can learn from this. Show people what is happening while they wait, and a slow process starts to feel fair.",
            "The bakery also limits choice early in the day. Fewer options mean faster decisions at the counter.",
        ],
        "notes": [(22.0, "Ties in with the queue position work in Earmark.")],
    },
    {
        "title": "A short history of the semicolon",
        "site": "Margins", "author": "Lewis Grant", "published": "2026-09-18",
        "keywords": ["punctuation", "typography", "history"], "favourite": 0,
        "paragraphs": [
            "The semicolon first appeared in print in Venice at the end of the fifteenth century. It was meant to sit between a comma and a colon in strength.",
            "Writers have argued about it ever since. Some see it as elegant; others think it shows a writer who couldn't decide where a sentence should end.",
        ],
        "notes": [],
    },
    {
        "title": "How to read more without reading faster",
        "site": "Slow Notes", "author": "", "published": "",
        "keywords": ["reading", "habits", "audio"], "favourite": 0,
        "paragraphs": [
            "Speed reading rarely works. Comprehension drops as soon as you push past a comfortable pace.",
            "A better approach is to find more time. Listening on a walk or a commute turns dead time into reading time.",
            "Keep a note of one idea per article. Over a year, those notes become more useful than any number of half remembered pages.",
        ],
        "notes": [(10.0, "Exactly why I built this.")],
    },
]


def _sentences(p: str) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?;])\s+(?=[A-Z])", p.strip()) if s]


def _timings(paragraphs: list[list[str]]) -> tuple[list[dict], float]:
    t, segs = 3.0, [{"start": 0.0, "end": 3.0, "p": -1, "s": -1}]  # spoken intro
    for pi, para in enumerate(paragraphs):
        for si, s in enumerate(para):
            d = max(1.5, len(s.split()) / 2.6)
            segs.append({"start": round(t, 2), "end": round(t + d, 2), "p": pi, "s": si})
            t += d + 0.3
        t += 0.5
    return segs, round(t, 2)


def main() -> None:
    db.init()
    with db.db() as c:
        c.execute("DELETE FROM articles WHERE url LIKE 'https://example.com/sample/%'")
    now = time.time()
    for i, a in enumerate(SAMPLES):
        paras = [_sentences(p) for p in a["paragraphs"]]
        segs, duration = _timings(paras)
        aid = db.create(f"https://example.com/sample/{i + 1}")
        db.update(
            aid, title=a["title"], site=a["site"], author=a["author"] or None,
            published=a["published"] or None, status="ready", progress=1.0,
            paragraphs=paras, segments=segs, keywords=a["keywords"],
            favourite=a["favourite"], duration=duration,
            word_count=sum(len(p.split()) for p in a["paragraphs"]),
            added_at=now - i * 86400 * 2,
        )
        art = db.get(aid)
        for at, text in a["notes"]:
            db.add_note(art, at, text)
    fid = db.create("https://example.com/sample/failed")
    db.update(fid, status="failed", error="Couldn't find an article on that page.", added_at=now - 3600)
    print(f"Added {len(SAMPLES) + 1} sample articles.")


if __name__ == "__main__":
    main()
