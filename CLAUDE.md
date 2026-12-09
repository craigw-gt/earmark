# Earmark: notes for Claude Code

Earmark is a private, self-hosted web app. You share or paste an article link, and it strips the page down to the article, voices it with an open-source text-to-speech model, and keeps the audio, text and your notes in a personal library. One owner per install, behind a passcode. The repository is public and MIT-licensed, so **never commit personal details**: no domains, IP addresses, passcodes, keys or names.

## How to work in this repo

- The owner is a product designer, not a developer. Explain changes in plain language and show visual changes (screenshots) before calling them done.
- British English everywhere, in UI copy and docs. Don't use em dashes (—) in any written text, including UI copy, docs and commit messages.
- Keep it simple and cheap to run: one small VPS, no paid APIs, no build step, no JavaScript framework. (Speechify is used only on its free allowance, and Lewis takes over when that runs out.)
- After any change to a stylesheet or template, bump the `?v=` number on the stylesheet link in `app/templates/base.html` so phones don't keep an old cached copy.

## Stack

- **Python 3.13**, FastAPI with Jinja2 templates, served by uvicorn. kokoro-onnx doesn't support Python 3.14 yet, so the server uses a uv-managed 3.13.
- **SQLite** (WAL mode, foreign keys on) in `data/earmark.db`; audio in `data/audio/`.
- **Extraction:** httpx fetch with a browser User-Agent, then trafilatura for the text and metadata. Keywords come from YAKE, filtered by wordfreq so they aren't too generic.
- **Voice:** kokoro-onnx 0.6.x (`models/kokoro-v1.0.onnx` and `models/voices-v1.0.bin`), voice `bm_lewis`, language `en-gb`. Phonemisation runs under a lock, but sentences are voiced in parallel threads, one per core, capped at 4. ffmpeg encodes 64k mono MP3, with PCM piped in so memory stays flat. Per-sentence timings drive the read-along highlight and a WebVTT transcript.
- **Speechify (optional):** with `SPEECHIFY_API_KEY` set, the server voices articles through Speechify's API first (model simba-3.5, raw 24kHz PCM, one paragraph per request, at most 3 at once and 1 a second). Word timings in its reply become the per-sentence timings. Lewis (Kokoro) is the backup.
- **Frontend:** plain server-rendered HTML plus small vanilla JS files. It's a PWA with a share target (`/share`), so it appears in the Android share menu. A Media Session handles lock-screen controls.

## Layout

- `app/config.py`: settings read from `.env`. See `.env.example`.
- `app/db.py`: schema and queries. Tables are `articles`, `notes` (cascade on delete) and `settings`. New columns are added in `init()` for databases made before them.
- `app/extract.py`: fetching, cleaning, sentence splitting, keywords and link finding (`find_urls` handles several links at once).
- `app/tts.py`: model loading, parallel rendering, MP3 encoding and VTT output.
- `app/speechify.py`: Speechify voicing, the voice pool and choosing a voice per author, the monthly character count, and problem tracking (the warning banner).
- `app/names.py`: common first names, to guess an author's gender for the voice.
- `app/worker.py`: a single background thread with a FIFO queue. Articles are voiced one at a time. `ahead_of()` reports a waiting article's place in the queue. Deleting an article mid-render cancels it. It also shares the queue with the helper (below): while the helper has checked in within 30 seconds, the server leaves waiting articles to it, and takes back any the helper hasn't reported on for 3 minutes. While Speechify is usable, the server takes every article itself and the helper only gets the ones Speechify couldn't do (they're read by Lewis).
- `app/main.py`: all routes and the `THEMES` registry, which maps each theme id to its label, stylesheet and browser bar colour.
- `app/lab.py`: throwaway prototypes under `/lab`, behind the login and kept apart from the main app (templates in `app/templates/lab/`, files in `app/static/lab/`). `EXPERIMENTS` lists them on the Feed page's Lab card. The first is `/lab/voice`: hands-free voice notes with the Web Speech API (say a wake phrase such as "Earmark note", then dictate; "cancel" discards; the phrase, strictness and silence are settings), saving to a scratch list in the browser only.
- `app/templates/`: `base.html`, `home.html`, `library.html`, `article.html`, `settings.html` (labelled "Feed" in the nav, and holding the theme picker), `login.html`, and partials `_item.html` and `_mark.html`.
- `app/static/`: one stylesheet per theme (`app.css`, `editorial.css`), plus `app.js`, `article.js` (player, read-along, notes, Discuss/Copy/Share), `sw.js`, `fonts/` (OFL, self-hosted) and `icons/`.
- `deploy/`: `setup.sh` (one-time install), `update.sh` (git pull, reinstall, restart) and the systemd unit.
- `scripts/`: model download, icon generation, `seed_demo.py` (sample articles for UI work) `helper.py` (the helper, below) and `helper_login_item.sh` (runs the helper at login on a Mac). `requirements-helper.txt` holds the helper's extra package, a bundled ffmpeg.
- `design/`: design.md files used to create the themes.

## Themes

There are two, switchable under Feed → Appearance: Deconstructivist (`app.css`, the default) and Editorial (`editorial.css`). Both style the same templates, so a template change has to be checked in both. Both carry the tag rollover "jiggle", which runs on mouse or trackpad only and respects reduced motion. A saved theme that no longer exists falls back to Deconstructivist.

## Features in place

- Paste one link or up to 25, one per line. They're queued and voiced in order, and each waiting article shows how many are ahead of it.
- Android share-sheet adding.
- A library with search (covering titles, text, keywords and notes), favourites and keyword filters.
- An article page with a player, read-along highlighting and note pins in the text.
- Timestamped notes: tapping Note pauses playback, and saving resumes it.
- Resume playback. The player saves your place on the server (every 10 seconds of listening, and on pause, jump, finish and closing the page), so another device carries on from it. Library cards show "N min left" or "Played". Opening a page doesn't move your place until you press play. Share-link visitors keep their place in their own browser.
- Discuss with Claude (hands the text and notes over, never using the owner's account), Copy text, and share links for a single article.
- A private podcast feed (RSS with a VTT transcript) for apps such as AntennaPod. Spotify can't take private feeds.
- Login by passcode, with rate limiting.
- **Voicing helper.** The owner's own computer can voice articles for the server, several times faster. `scripts/helper.py` runs there and talks to `/helper/*` routes with a `HELPER_KEY` bearer token (those routes return 404 when no key is set). It claims an article, extracts and voices it locally, reports progress, then uploads the MP3, text and timings. Each claim carries its own token, so a late upload after the server has taken an article back is refused. Article pages show "Voicing on {HELPER_NAME}".
- **Speechify voices.** Nine British voices (Alec, Edmund, Hugh, Michael, John; Imogen, Beatrice, Marnie, Marian), excluding Benjamin, Hamish and Catriona at the owner's request. The first author's first name picks a man's or woman's voice; the same author always gets the same voice (a hash picks within the pool, so keep the order of `VOICES`); no author means any voice. Each article uses one engine from start to finish: if Speechify fails partway, the whole article is redone by Lewis. The articles table's `voice` column holds the Speechify voice id, or NULL for Lewis. While an article is being voiced, its card and page show a tag with a pulsing dot naming the engine at work, "Speechify" or "Lewis" (`worker.engine_of`, kept in memory). Finished cards and article pages say "AI voice: Name" (Speechify's API terms require disclosing AI voices). Feed → Voices shows the month's character count against `SPEECHIFY_MONTHLY`, an Always Lewis switch and a Check now button.
- **Speechify warning.** A refused key (401/403) shows a warning on every signed-in page straight away; network errors, 5xx or other refusals do after 3 in a row. Lewis reads while it's showing. The worker re-checks with a free `GET /v1/voices` every 6 hours (hourly during a problem), and a success clears it. Running out of the allowance isn't a problem: it only shows under Feed → Voices.

## Running locally

```
uv venv --python 3.13 && uv pip install -r requirements.txt
bash scripts/download_models.sh
cp .env.example .env   # set PASSCODE and SECRET_KEY
uvicorn app.main:app --reload
```

To work on the UI, run `.venv/bin/python -m scripts.seed_demo` to add sample articles instead of waiting for renders. The app reads settings from the environment, so load `.env` first (`set -a; . ./.env; set +a`), and quote values with spaces. In the Claude app, the preview can't read files in Documents, so start uvicorn from a shell and let `.claude/launch.json` attach to port 8000.

To test the helper locally, set `HELPER_KEY` in `.env` and point `.env.helper` at `http://localhost:8000` with the same key. `FFMPEG` can point at the bundled ffmpeg from `imageio_ffmpeg.get_ffmpeg_exe()` if ffmpeg isn't installed.

## Deployment

The app runs on a small Ubuntu VPS (1 vCore, 2GB). There, the code lives at `/opt/earmark`, runs as the `earmark` user under systemd, and sits behind Caddy for automatic HTTPS. To ship a change: commit and push to GitHub, then on the server run `sudo bash /opt/earmark/deploy/update.sh`. Claude Code does both steps: after pushing, it runs the update on the server over SSH. The owner will give you the server address. It isn't recorded here because the repo is public.

On one core, a 10-minute article takes about 8 minutes to voice.

## Backlog

1. **Weekly summaries.** Each week, from Sunday to Sunday, gather the articles added into a newsletter-style summary: a short read on each one, summarised by Claude, with a link to listen to that article. Version 1 isn't an email. Instead, a link at the top of the UI leads to the weekly summaries. Ideally, a notification on the owner's phone says when a new summary is ready to read (web push to the installed app). Before building, decide how the summaries are made: calling Claude's API costs money, which goes against "no paid APIs".
2. **Autoplay the next article.** When an article finishes playing, carry straight on to the next one in the list being played from, skipping any already listened to (a saved place within 10 seconds of the end) and any still waiting to be voiced. By default "next" means the next oldest article. If the list has been reordered by dragging (item 4), or filtered to one keyword (tag) or to Favourites on the library page, autoplay follows that list and its order instead. Autoplay is on by default, with a setting to turn it off. It should keep working with the phone locked, through the Media Session.
3. **Listening progress on cards.** Mark each card clearly when the article has been listened to completely, and show a percentage complete for partial listens (for example "40% listened"). Cards today show "Played" or "N min left" in small text; this replaces that with something easier to spot at a glance, checked in both themes.
4. **Reorder the library by dragging.** Drag cards to set your own order, and keep it on the server. Autoplay (item 2) plays in the order of the list you're in: your dragged order, a keyword (tag) filter, or Favourites. Decide before building how a dragged order mixes with newly added articles (probably they go to the top), and make dragging work on a phone without getting in the way of scrolling.
5. **Remove tags from the Feed page.** Add a section under Feed listing every keyword (tag) with how many articles use it, with a way to remove a tag from all articles at once. Ask before removing, since it can't be undone.
6. **Pin tags.** Pin a keyword (tag) so it always shows among the first in the library's tag list, ahead of the rest (which stay sorted by how many articles use them). Pins are kept on the server, so every device sees them. Pin and unpin from the tag list under Feed (item 5), and perhaps by a long press on the library.
7. **Tag list on two lines, with "show all".** On the library page, the tag list wraps onto at most two lines instead of scrolling sideways, with a chevron button to expand it and show every tag (and collapse it again). Pinned tags (item 6) come first. Check both themes and a phone-width screen.
8. **Better tags.** Tags are picked automatically by YAKE plus a word-frequency filter (`suggest_keywords` in `app/extract.py`), and too many are meaningless. Real examples from the live library: "n't" (twice), "twelve years", "opens", "leaving google", "billions", "fiscal year", "cohen". Good ones: "prototype", "problem definition", "openai", "nvidia", "anthropic". Rules to apply:
   - Never word fragments. (Done: "n't" came from curly apostrophes, which are now treated like straight ones, and contraction fragments are rejected.)
   - No numbers, amounts or time spans ("twelve years", "billions", "fiscal year", "2030").
   - No verbs or verb-led phrases ("opens"). Cut a phrase down to the named thing in it: "leaving google" becomes "google".
   - Prefer named companies, products and technologies (OpenAI, NVIDIA, Google) and topic nouns or phrases (prototype, problem definition, design skills).
   - People only by full name, never a lone surname ("cohen").
   - Reuse tags already in the library when an article mentions them, so tags group articles together rather than each article getting its own one-off tags.
   - Show names with their proper capitals (OpenAI, NVIDIA) while still matching regardless of case.
   - Fewer, better tags: up to 6, and 3 good ones beat 6 weak ones.
   - Tags should be useful to the owner professionally. The owner is a product designer, so many articles are about that field. Each article should get two kinds of tag: **professional topics** from a vocabulary of the field (for example user research, usability testing, prototyping, design systems, interaction design, accessibility, product strategy, problem definition, discovery, design leadership, design careers, AI in design), and **specific tags** that pin the article down (companies, products, technologies, named methods: OpenAI, NVIDIA, Figma, jobs to be done). Match the vocabulary by meaning, not only exact words: an article about testing an app with five users is "usability testing" even if that phrase never appears. Keep the vocabulary editable (a list under Feed, seeded with product design topics) rather than hard-coded, since the repo is public and other installs may work in other fields. Articles outside the field still get sensible topic tags.
   - **Apply a new topic to existing articles.** New articles are always checked against the whole vocabulary as they're added, so a topic only needs applying to older articles once: when it's first created, or when its wording is edited (which changes what it means). Such topics are marked "Not yet applied", with one button to apply them. It reviews every existing article by meaning, then shows the matches first (title, plus the passage that matched, strongest first, each with a tick box), and only tags the ones the owner confirms. After that the topic counts as applied and has no button. Never remove tags this way, and remember tags the owner has removed from an article or unticked, so neither a sync nor a later change re-adds them. If the matching method itself is ever improved, offer a one-off re-check of everything rather than per-topic buttons. It should be quick: it compares the topic with a compact summary stored for each article when it's voiced, without re-reading the articles.
   Most of these need to know which words are names, nouns or verbs. A small free language model such as spaCy's `en_core_web_sm` (MIT licence, small enough for the server) can do that offline. Decide whether to re-tag existing articles (keeping any tags added by hand) once it's built.
