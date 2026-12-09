"""Re-tag existing articles with the current tagging rules (app/tags.py).

    python -m scripts.retag           # show what would change
    python -m scripts.retag --apply   # make the changes

Tags you added by hand are kept: for articles tagged before the current
rules, a tag counts as added by hand if the old keyword method wouldn't have
picked it. Tags you removed by hand stay removed. Checking stores each
article's vectors, which later topic matching reuses. Applying also marks every
topic in your list as applied, since every article has been checked for it."""
import json
import sys

from app import db, extract, tags


def main(apply: bool) -> None:
    db.init()
    for a in db.search(limit=100000):
        if a["status"] != "ready" or not a["paragraphs"]:
            continue
        a = db.get(a["id"])
        if a.get("tags_auto") is not None:
            auto = {t.lower() for t in json.loads(a["tags_auto"])}
        else:  # tagged by the old method: whatever it would pick counts as automatic
            old = extract.suggest_keywords(a["title"] or "", a["paragraphs"]) + \
                  [k.replace("'", "’") for k in extract.suggest_keywords(a["title"] or "", a["paragraphs"])]
            auto = {t.lower() for t in old} | {"n’t", "n't"}
        by_hand = [t for t in a["keywords"] if t.lower() not in auto]
        new = tags.suggest(a, tags.vectors(a), [])  # makes and saves the vectors if missing
        merged = new + [t for t in by_hand if t.lower() not in {x.lower() for x in new}]
        print(f"\n{a['title']}\n  before: {', '.join(a['keywords']) or '(none)'}\n  after:  {', '.join(merged)}"
              + (f"\n  kept (added by hand): {', '.join(by_hand)}" if by_hand else ""))
        if apply:
            db.update(a["id"], keywords=merged, tags_auto=json.dumps(new))
    if apply:
        tags.save_topics([{**t, "applied": True} for t in tags.topics()])
        print("\nDone. All topics marked as applied.")
    else:
        print("\nNothing changed. Run with --apply to make these changes.")


if __name__ == "__main__":
    main("--apply" in sys.argv)
