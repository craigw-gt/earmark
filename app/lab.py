"""Lab: throwaway prototypes, kept apart from the main app. Each experiment
has its own page under /lab, behind the usual login, and is listed on the
Feed page. Delete an experiment's route, template and static files to drop it."""
from fastapi import Request

from . import db, tts

EXPERIMENTS = [  # (address, name, one-line description), shown on the Feed page
    ("/lab/voice", "Hands-free voice notes", "Say a wake phrase such as \"Earmark note\" while listening to dictate a note."),
]


def register(app, templates, require_login) -> None:
    @app.get("/lab/voice")
    def lab_voice(request: Request, a: str = ""):
        require_login(request)
        ready = [x for x in db.search(limit=100) if x["status"] == "ready"]
        article = next((x for x in ready if x["id"] == a), ready[0] if ready else None)
        return templates.TemplateResponse(request, "lab/voice.html", {
            "articles": ready, "a": article, "intro": tts.intro_line(article) if article else "",
        })
