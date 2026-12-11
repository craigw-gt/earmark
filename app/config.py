"""Settings, read from environment variables (see .env.example)."""
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


APP_NAME = _env("APP_NAME", "Earmark")
THEME = _env("THEME", "deconstructivist")  # starting theme; change it later in Settings
PASSCODE = _env("PASSCODE")  # required: the only login
SECRET_KEY = _env("SECRET_KEY") or secrets.token_hex(32)  # signs the login cookie
BASE_URL = _env("BASE_URL", "http://localhost:8000").rstrip("/")

DATA_DIR = Path(_env("DATA_DIR", str(ROOT / "data")))
AUDIO_DIR = DATA_DIR / "audio"
DB_PATH = DATA_DIR / "earmark.db"

MODEL_DIR = Path(_env("MODEL_DIR", str(ROOT / "models")))
MODEL_FILE = MODEL_DIR / _env("MODEL_FILE", "kokoro-v1.0.onnx")
VOICES_FILE = MODEL_DIR / "voices-v1.0.bin"
VOICE = _env("VOICE", "bm_lewis")
VOICE_LANG = _env("VOICE_LANG", "en-gb")
MP3_BITRATE = _env("MP3_BITRATE", "64k")  # mono speech; 64k is plenty
FFMPEG = _env("FFMPEG", "ffmpeg")  # path to ffmpeg, if it isn't on the PATH

# Optional: a key that lets a computer of yours voice articles for this server
# (see scripts/helper.py). Leave it empty and the server voices everything itself.
HELPER_KEY = _env("HELPER_KEY")
HELPER_NAME = _env("HELPER_NAME", "your computer")  # shown as "Voicing on your computer"

# Optional: Speechify's API for nicer voices, on its free monthly allowance.
# Article text is sent to Speechify. Without a key, Lewis (Kokoro) reads everything.
SPEECHIFY_API_KEY = _env("SPEECHIFY_API_KEY")
SPEECHIFY_MODEL = _env("SPEECHIFY_MODEL", "simba-3.5")
SPEECHIFY_MONTHLY = int(_env("SPEECHIFY_MONTHLY", "333000"))  # free characters a month on that model

# Days a login lasts on a device
SESSION_DAYS = int(_env("SESSION_DAYS", "90"))

# Text sent to Claude with the article when you tap "Discuss with Claude"
DISCUSS_PROMPT = _env(
    "DISCUSS_PROMPT",
    "I'd like to discuss this article. Start with a short summary of its main "
    "argument, then point out anything weak, missing or worth questioning.",
)

AUDIO_DIR.mkdir(parents=True, exist_ok=True)
