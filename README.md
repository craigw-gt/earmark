# Earmark

Save an article, listen to it later. Earmark is a small self-hosted web app that turns article links into audio read by a natural-sounding voice, with the text attached.

- **Share from any app.** It installs as a PWA on Android, so it appears in the share sheet.
- **Add several at once.** Paste up to 25 links, one per line, and they're voiced one after another. Each waiting article shows how many are ahead of it.
- **Clean text only.** Adverts, navigation and cookie banners are stripped using [trafilatura](https://github.com/adbar/trafilatura).
- **A good free voice.** [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) runs on your own server via [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx). The default is `bm_lewis`, a British English male voice. There are no API costs and no per-article fees.
- **Read along.** The sentence being spoken is highlighted, and you can tap any sentence to jump to it.
- **Timestamped notes.** Tap Note and playback pauses. Type your thought and save, and playback picks up again. Each note is pinned to the sentence you were hearing, and notes are included when you copy the text or discuss it with Claude.
- **A private podcast feed.** Episodes include synced transcripts (`podcast:transcript`, WebVTT), so you get lock-screen controls and offline listening in apps such as AntennaPod.
- **A library.** Search, favourites and auto-suggested keywords that you can edit.
- **Discuss with Claude.** Sends the article to the Claude app on the device you're using, through the system share sheet. The server holds no API key or account.
- **Share one article.** Each share is a revocable link to a single article, never to your library.

It runs comfortably on a 1 vCPU / 2GB VPS. See **[SETUP.md](SETUP.md)** for a step-by-step guide written for non-developers.

## How it works

```
share/paste URL → fetch page → extract article (trafilatura) → suggest keywords (YAKE)
               → speak each sentence (Kokoro) → MP3 + per-sentence timings
               → library page with synced text + private RSS feed with VTT transcript
```

One background worker processes articles one at a time. The data is a SQLite file and a folder of MP3s in `data/`.

## Run locally

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
./scripts/download_models.sh            # ~350MB
cp .env.example .env                     # set PASSCODE, BASE_URL=http://localhost:8000
set -a; . ./.env; set +a
uvicorn app.main:app --reload
```

You'll also need `ffmpeg` installed.

## Configuration

All settings are environment variables. See `.env.example`. To use another voice, set `VOICE` (Kokoro v1.0 voice IDs such as `bf_emma` or `bm_george`) and `VOICE_LANG` (`en-gb` or `en-us`).

## Please use it responsibly

Earmark is built for personal listening. Audio generated from someone else's article is still their work. Share links are meant for sending a single article to a friend, not for public republishing.

## Licence

MIT. Kokoro model weights are Apache 2.0. Bundled fonts (Libre Franklin, Courier Prime, Oswald, Anton, Inter, JetBrains Mono, Fraunces, Source Serif 4, Bodoni Moda, Playfair Display, Pirata One, Cormorant Garamond, Inter Tight) are SIL Open Font License 1.1; licences are in `app/static/fonts/`.
