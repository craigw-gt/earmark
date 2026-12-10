# Earmark: notes for Claude Code

Earmark is a private, self-hosted web app. You share or paste an article link, and it strips the page down to the article, voices it with an open-source text-to-speech model, and keeps the audio, text and your notes in a personal library. One owner per install, behind a passcode. The repository is public and MIT-licensed, so **never commit personal details**: no domains, IP addresses, passcodes, keys or names.

## How to work in this repo

- The owner is a product designer, not a developer. Explain changes in plain language and show visual changes (screenshots) before calling them done.
- British English everywhere, in UI copy and docs. Don't use em dashes (—) in any written text, including UI copy, docs and commit messages.
- Keep it simple and cheap to run: one small VPS, no paid APIs, no build step, no JavaScript framework. (Speechify is used only on its free allowance, and Lewis takes over when that runs out.)
- Add an entry to the top of `app/updates.py` for every change the owner would notice: the date, a short title and a sentence or two in plain language. It's shown in the Update log card under Feed.
- After any change to a stylesheet or template, bump the `?v=` number on the stylesheet link in `app/templates/base.html` so phones don't keep an old cached copy.

## Stack

- **Python 3.13**, FastAPI with Jinja2 templates, served by uvicorn. kokoro-onnx doesn't support Python 3.14 yet, so the server uses a uv-managed 3.13.
- **SQLite** (WAL mode, foreign keys on) in `data/earmark.db`; audio in `data/audio/`.
- **Extraction:** httpx fetch with a browser User-Agent, then trafilatura for the text and metadata. Tags (keywords) come from `app/tags.py` (see Tags below).
- **Voice:** kokoro-onnx 0.6.x (`models/kokoro-v1.0.onnx` and `models/voices-v1.0.bin`), voice `bm_lewis`, language `en-gb`. Phonemisation runs under a lock, but sentences are voiced in parallel threads, one per core, capped at 4. ffmpeg encodes 64k mono MP3, with PCM piped in so memory stays flat. Per-sentence timings drive the read-along highlight and a WebVTT transcript.
- **Speechify (optional):** with `SPEECHIFY_API_KEY` set, the server voices articles through Speechify's API first (model simba-3.5, raw 24kHz PCM, one paragraph per request, at most 3 at once and 1 a second). Word timings in its reply become the per-sentence timings. Lewis (Kokoro) is the backup.
- **Frontend:** plain server-rendered HTML plus small vanilla JS files. It's a PWA with a share target (`/share`), so it appears in the Android share menu. A Media Session handles lock-screen controls.

## Layout

- `app/config.py`: settings read from `.env`. See `.env.example`.
- `app/db.py`: schema and queries. Tables are `articles`, `notes` (cascade on delete) and `settings`. New columns are added in `init()` for databases made before them.
- `app/extract.py`: fetching, cleaning, sentence splitting, keywords and link finding (`find_urls` handles several links at once).
- `app/tts.py`: model loading, parallel rendering, MP3 encoding and VTT output.
- `app/speechify.py`: Speechify voicing, the voice pool and choosing a voice per author, the monthly character count, and problem tracking (the warning banner).
- `app/updates.py`: the update log shown under Feed, newest first. A pencil on each entry lets the owner add their own detail, saved in the setting `update_notes` (keyed `date|title`, so keep titles stable) via `POST /updates/note`.
- `app/names.py`: common first names, to guess an author's gender for the voice.
- `app/tags.py`: picking tags: the owner's topic list matched by meaning, names, rules, background tagging, and finding older articles for a new topic.
- `app/worker.py`: a single background thread with a FIFO queue. Articles are voiced one at a time. `ahead_of()` reports a waiting article's place in the queue. Deleting an article mid-render cancels it. It also shares the queue with the helper (below): while the helper has checked in within 30 seconds, the server leaves waiting articles to it, and takes back any the helper hasn't reported on for 3 minutes. While Speechify is usable, the server takes every article itself and the helper only gets the ones Speechify couldn't do (they're read by Lewis).
- `app/main.py`: all routes and the `THEMES` registry, which maps each theme id to its label, stylesheet and browser bar colour.
- `app/lab.py`: throwaway prototypes under `/lab`, behind the login and kept apart from the main app (templates in `app/templates/lab/`, files in `app/static/lab/`). `EXPERIMENTS` lists them on the Feed page's Lab card. The first is `/lab/voice`: hands-free voice notes with the Web Speech API (say a wake phrase such as "Earmark note", then dictate; "cancel" discards; the phrase, strictness and silence are settings), saving to a scratch list in the browser only.
- `app/templates/`: `base.html`, `home.html`, `library.html`, `article.html`, `settings.html` (labelled "Feed" in the nav, and holding the theme picker; each card is a `<details class="fold-card">` that opens and closes, remembered in `localStorage` as `feedOpen`, and a link such as `/settings#voice` opens that card; the card's height animates open and closed, skipped with reduced motion), `login.html`, and partials `_item.html` and `_mark.html`.
- `app/static/`: one stylesheet per theme (`app.css`, `editorial.css`), plus `app.js`, `article.js` (player, read-along, notes, Discuss/Copy/Share), `sw.js`, `fonts/` (OFL, self-hosted) and `icons/`.
- `deploy/`: `setup.sh` (one-time install), `update.sh` (git pull, reinstall, restart) and the systemd unit.
- `scripts/`: model download, icon generation, `seed_demo.py` (sample articles for UI work; they have no audio, so test the player with real articles), `retag.py` (re-tag existing articles with the current rules; shows changes unless run with `--apply`) `helper.py` (the helper, below) and `helper_login_item.sh` (runs the helper at login on a Mac). `requirements-helper.txt` holds the helper's extra package, a bundled ffmpeg.
- `design/`: design.md files used to create the themes.

## Themes

There are two, switchable under Feed → Appearance: Deconstructivist (`app.css`, the default) and Editorial (`editorial.css`). Both style the same templates, so a template change has to be checked in both. Both carry the tag rollover "jiggle", which runs on mouse or trackpad only and respects reduced motion. A saved theme that no longer exists falls back to Deconstructivist.

## Tags

Each article gets up to 6 tags, picked in the background as soon as its text is extracted (and again when the helper uploads it). Two models, both free and offline, load on first use: spaCy's `en_core_web_sm` (names and parts of speech) and `BAAI/bge-small-en-v1.5` via fastembed (meaning; downloaded once into `models/embed/`).

1. **Topics** from the owner's list (Feed → Tag topics, seeded with product design topics in `DEFAULT_TOPICS`), matched by meaning. Each article's text is stored as a few embedding vectors (`vectors` column). A topic fits if the mean of its two best-matching pieces scores at least `STRONG` (0.68) and is within `NEAR_BEST` of the article's best topic, or if the topic is named outright at least twice. Up to 3.
2. **Names** of companies, products and people mentioned at least twice. People only by full name: a lone surname counts towards a full name if a first name ever comes before it. Places, generic acronyms (AI, GPU, CEO), lone first names and ordinary words that are sometimes capitalised are left out. Up to 3.
3. **Library tags** the article mentions at least twice.
4. **Key phrases** (YAKE), only to make up at least 3 tags, and only nouns mentioned twice, with no numbers, dates, amounts or verbs.

Tags match regardless of capitals and keep their usual form (OpenAI, NVIDIA). `tags_auto` holds the last automatic pick, so re-tagging keeps tags added by hand. `tags_removed` holds tags the owner removed or turned down on that article, which are never added to it again; inactive tags (above) are blocked for every article. A new or reworded topic is marked "Not yet applied" with an Apply button: it lists older articles the topic fits (good matches ticked, possible ones from 0.62 unticked, each with the sentence that matched), and only the ticked ones get the tag.

## Features in place

- **Paste text, not just links.** The Add box also takes the words of a post. `extract.paste_kind` decides: 30 words or more once links are taken out is text, otherwise links; the Add screen shows which as you paste ("Text, 182 words" / "2 links found") with a switch to overrule it (`kind` = auto, text or links). `extract.pasted` cleans it: one paragraph per line, links, "…see more" and the like removed, hashtag-only lines dropped, inline hashtags turned into words. Hashtags become the first tags (#UserResearch → "user research", matched to existing tags, inactive ones skipped, up to 4). Stored with `source = 'text'`, an empty `url` and site "Pasted text"; no "Open original". The worker makes a title from the text before voicing (`tags.make_title`: the short sentence or opening clause closest in meaning to the whole, nudged towards the opening and the words it repeats). The spoken intro is skipped when the title is the opening sentence. Pasted text is always voiced on the server, never handed to the helper. The share menu saves shared text this way too when it's 30 words or more. Emoji and arrows are left out of the audio for every article (`tts.spoken`).
- Paste one link or up to 25, one per line. They're queued and voiced in order, and each waiting article shows how many are ahead of it.
- Android share-sheet adding.
- A library with search (covering titles, text, keywords and notes), favourites and keyword filters, plus an **Unheard** filter (`unheard=1`): articles not yet listened to the end, part-heard ones included. Autoplay ignores it, since it skips finished articles anyway.
- **Delete from the card.** Home and Library cards have a bin beside the title (`.item-del`, handled in `app.js`), shown on rollover with a mouse and always on touch screens. It asks first, then posts to `/a/{id}/delete` (which answers JSON when asked) and folds the card away. Beside it, a pencil (`.item-edit`, shown the same way) opens a small sheet to rename the article (`POST /a/{id}/title`); the audio isn't remade, so its spoken intro keeps the old title.
- **Listening progress on cards.** Finished articles (a saved place within 10 seconds of the end) show a "✓ Listened" badge; part-heard ones show "N% listened", and the heard share of the card's background is tinted from the left (class `heard`, `--p`): pale blue `#e3e8ff` in Deconstructivist, pale yellow `#fff9c4` in Editorial (graphite on its black cards).
- **Library tag list.** Wraps onto at most two lines, with a chevron button ("All N tags" / "Fewer tags") that expands and collapses it. Pinned tags come first, marked with a pin, then the rest by how many articles use them (`tags_in_order` in `main.py`).
- **Tags in your library** (Feed, `id="tags"`), in two tabs. **Active**: every tag with its article count, a Pin button (setting `tag_pins`, a JSON list in pin order) and Deactivate, which asks first, takes the tag off every article and adds it to the library-wide inactive list (setting `tags_inactive`, `tags.inactive()`), so automatic tagging never gives it to any article. **Inactive**: each tag with Reactivate (`tags.reactivate`), which re-indexes it: it's added to every ready article it fits (by meaning for a topic, otherwise mentioned at least twice), ignoring the 6-tag limit but skipping articles it was removed from by hand. Adding an inactive tag by hand on an article reactivates it without re-indexing. On first run, tags removed before the list existed and now on no article are moved onto it.
- An article page with a player, read-along highlighting and note pins in the text.
- **"In brief" summary** at the top of each article: 1 to 3 of the article's own sentences (1 for short pieces, 3 for long ones), picked offline in `tags.summarise` so it costs nothing. Candidates must be complete sentences (spaCy finds a subject and main verb); they're scored by closeness in meaning to the whole article and to the title, with a small nudge towards the opening, and repeats are avoided. Stored in the `summary` column as `[[paragraph, sentence], ...]`, made in the background with the tags; articles without one are queued at startup. Tapping a summary sentence plays from that point.
- Timestamped notes: tapping Note pauses playback, and saving resumes it.
- **Car mode** (article pages, the "Car mode" button under the player; `car` overlay in `article.html`, code in `article.js`). Two huge buttons: Note (about two-thirds of the screen) and Play/Pause, plus an Exit button. Tapping Note pauses and dictates with the Web Speech API (`en-GB`); the note saves after 2.5 seconds of quiet or a second tap, and gives up after 8 seconds of silence; Play/Pause becomes Cancel meanwhile. Tones (Web Audio) and vibration confirm listening, saved, cancelled and failed. A screen wake lock keeps the phone awake while it's on. It's remembered in `localStorage` (`carMode`), so it stays on across autoplay and reloads until switched off.
- Resume playback. The player saves your place on the server (every 10 seconds of listening, and on pause, jump, finish and closing the page), so another device carries on from it. Library cards show "N min left" or "Played". Opening a page doesn't move your place until you press play. Share-link visitors keep their place in their own browser.
- **Your own order.** In the full library list (not a search, tag or Favourites view), each card has a grip handle on the right: drag it, or focus it and use the arrow keys, to move the card (`static/reorder.js`). While dragging, the card follows the finger and the others glide aside (CSS `translate`, which adds to each card's tilt); on release it eases into the gap, and only then is the list reordered. Reduced motion skips the animation. Only the grip starts a drag, so swiping elsewhere still scrolls. `POST /library/order` saves the whole list as `sort_key` values; the library sorts by `COALESCE(sort_key, added_at)`, and saved keys never go above the highest they had, so new articles arrive at the top. The home page's Recent list stays newest first.
- **Autoplay.** When an article finishes, the next one down the list it was opened from plays on (the library in your order, with its search, tag or Favourites filter, kept in `sessionStorage` as `playlist`), skipping finished ones (within 10 seconds of the end) and ones not voiced yet. `/a/{id}/next` picks it. The next page is swapped into `<main>` and `article.js` re-runs, rather than opening a new page, so it keeps playing with the phone locked; the lock screen's "next" button does the same. On by default; Feed → Playback turns it off (setting `autoplay`).
- Discuss with Claude (hands the text and notes over, never using the owner's account), Copy text, and share links for a single article.
- A private podcast feed (RSS with a VTT transcript) for apps such as AntennaPod. Spotify can't take private feeds.
- Login by passcode, with rate limiting.
- **Voicing helper.** The owner's own computer can voice articles for the server, several times faster. `scripts/helper.py` runs there and talks to `/helper/*` routes with a `HELPER_KEY` bearer token (those routes return 404 when no key is set). It claims an article, extracts and voices it locally, reports progress, then uploads the MP3, text and timings. Each claim carries its own token, so a late upload after the server has taken an article back is refused. Article pages show "Voicing on {HELPER_NAME}".
- **Speechify voices.** Nine British voices (Alec, Edmund, Hugh, Michael, John; Imogen, Beatrice, Marnie, Marian), excluding Benjamin, Hamish and Catriona at the owner's request. The first author's first name picks a man's or woman's voice; the same author always gets the same voice (a hash picks within the pool, so keep the order of `VOICES`); no author means any voice. Each article uses one engine from start to finish: if Speechify fails partway, the whole article is redone by Lewis. The articles table's `voice` column holds the Speechify voice id, or NULL for Lewis. While an article is being voiced, its card and page show a tag with a pulsing dot naming the engine at work, "Speechify" or "Lewis" (`worker.engine_of`, kept in memory). Finished cards and article pages say "AI voice: Name" (Speechify's API terms require disclosing AI voices). The Add screen has a "Read by Lewis" tick box (shown while Speechify is in use), which saves the allowance for reference articles; it's stored per article in the `voice_pref` column. Feed → Voices shows the month's character count against `SPEECHIFY_MONTHLY`, an Always Lewis switch and a Check now button.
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
2. **Remove a tag by right-click or long press.** Right-clicking a tag (or a long press on a phone) offers to remove it.
3. **Add a tag from the article text.** Right-click (or long press) selected text in an article to add it as a tag.
4. **Regular backups.** Periodically download a copy of the site's data (the SQLite database, which holds articles, notes, tags and settings, plus the audio in `data/audio/`) from the server to somewhere safe, such as the owner's Mac. Decide how: a scheduled job on the Mac that pulls a copy, or one on the server; how often; and how many old copies to keep.
5. **Claude connector.** A read-only remote MCP server at `/mcp`, so the owner can search and read their library, notes included, from any Claude chat. A static bearer key (stored only as a hash, made and revoked on a new Feed card), four tools (search, get article, keywords, overview) and FTS5 search. The owner's full brief is in `backlog/claude-connector.md`: follow it, starting with a plan for the owner to approve.
6. **Filter by date.** Let the owner filter the library by when articles were published: last 3 months, last 6 months, last 12 months, and older than 12 months. Pages already give a published date where trafilatura finds one (the `published` column); the gaps need more work, such as reading the date from the article's own text. To discuss before building: what happens to articles with no date (pasted text, and pages that don't give one), for example falling back to the date added, or an "Undated" option; and whether the filter goes by published date or date added.
7. **Stop voicing.** A stop button on an article that's being voiced (its card and page), to cancel the conversion without deleting the article. Deleting mid-render already cancels it in `worker.py`, so this can build on that. To decide: what the article becomes afterwards (text only, with a "Voice it" button to start again), and whether stopping a Speechify render keeps the characters already used.
