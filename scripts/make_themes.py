"""Build studio.css and voicebox.css from app.css (run: python3 scripts/make_themes.py): same layout and components,
with the Deconstructivist tilts, offset shadows and slabs taken out, then each
theme's own tokens, fonts and shapes on top."""
import pathlib, re, sys

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).resolve().parent.parent)
base = (root / "app/static/app.css").read_text()
body = base[base.index("* { box-sizing"):]


def untilt(css: str) -> str:
    # small rotations are decorative tilts; big ones (chevrons, the cog, spinners) are functional
    def fix(m):
        deg = float(m.group(1))
        return "" if abs(deg) <= 10 else m.group(0)
    css = re.sub(r"\s?rotate\((-?[\d.]+)deg\)\s?", lambda m: fix(m) or " ", css)
    css = re.sub(r"transform:\s*;", "transform: none;", css)
    css = re.sub(r"transform:\s*}", "transform: none; }", css)
    css = re.sub(r"transform:\s+([^;}]*?)\s+;", r"transform: \1;", css)
    return css


common = untilt(body)
common = common.replace("content: \"— \"", "content: none")  # no em dash before the byline

FLAT = """
/* ---------- flat: no tilts, offset shadows or slabs ---------- */
*, *::before, *::after { box-shadow: none !important; }
.item:nth-child(n) { margin-left: 0; margin-right: 0; }
.note:nth-child(even) { margin-left: 0; }
.doc-head h1::before { content: none; }
.exploded .x1, .exploded .x2, .exploded .x3 { transform: none; display: inline; }
.chip:not(.add):hover { animation: none; }
.btn:hover, .btn:active, .note-btn:active, .controls .play:active { transform: none; }
@media (hover: hover) { .controls .play:hover { transform: none; } }
.item.dragging { transform: scale(1.02); }
.working .bar span { background: var(--primary); }
"""

studio_head = """/* Earmark: "Studio" theme (design/studio-design.md).
   Plain white, Inter type, one blue accent for the main action and links,
   softly rounded. Two weights (400 and 600), sentence case, no shadows:
   sections are separated by space or a hairline border. */

@font-face { font-family: "Inter"; font-weight: 100 900; font-display: swap; src: url(/static/fonts/inter-latin-wght-normal.woff2) format("woff2"); }
@font-face { font-family: "JetBrains Mono"; font-weight: 400; font-display: swap; src: url(/static/fonts/jetbrains-mono-latin-400-normal.woff2) format("woff2"); }

:root {
  --primary: #1f4fd1;
  --on-primary: #ffffff;
  --accent: var(--primary);
  --on-accent: var(--on-primary);
  --bg: #ffffff;
  --surface: #f5f5f4;
  --surface-strong: #e4e4e0;
  --border: #e4e4e0;
  --text: #1c1c1a;
  --text-muted: #6b6b66;
  --bad: #c62828;

  --display: "Inter", ui-sans-serif, system-ui, sans-serif;
  --body: "Inter", ui-sans-serif, system-ui, sans-serif;
  --mono: "JetBrains Mono", ui-monospace, monospace;

  --xs: 4px; --sm: 8px; --md: 16px; --lg: 24px; --xl: 40px; --xxl: 64px;
  --r-sm: 4px; --r-md: 8px; --r-lg: 12px; --r-full: 9999px;
  --rule: 1px solid var(--border);
  --shadow: none; --shadow-sm: none;

  --paper: var(--bg); --card: var(--surface); --ink: var(--text); --muted: var(--text-muted); --line: var(--border);
  color-scheme: light;
}

"""

studio_tail = FLAT + """
/* ---------- Studio ---------- */
* { text-transform: none !important; }
body *:not(h1):not(h2):not(.exploded *):not(.brand):not(.brand *) { letter-spacing: normal !important; }
body { font: 400 16px/1.5 var(--body); }
h1, h2 { font-weight: 600; letter-spacing: -0.02em; line-height: 1.1; }
a { text-decoration-thickness: 1px; }
:focus-visible, input:focus, textarea:focus { outline: 2px solid var(--primary); outline-offset: 2px; }

.topbar { border-bottom: var(--rule); padding-top: max(12px, env(safe-area-inset-top)); padding-bottom: 12px; }
.brand { font: 600 20px/1 var(--display); letter-spacing: -0.02em; }
.brand .mark { color: var(--primary); }
.topbar nav { gap: var(--xs); }
.topbar nav a { font: 400 15px/1 var(--body); padding: 8px 12px; border: 0; border-radius: var(--r-md); color: var(--text-muted); }
.topbar nav a.on { background: var(--surface); color: var(--text); font-weight: 600; }
.topbar nav a:not(.on):hover { background: var(--surface); color: var(--text); }
.topbar nav a.nav-cog { padding: 7px 9px; }

.btn { min-height: 44px; padding: 12px 20px; font: 600 16px/1.2 var(--body); border: 0; border-radius: var(--r-md);
  background: var(--surface); color: var(--text); transition: background-color .15s, filter .15s; }
.btn:hover { background: var(--border); }
.btn:active { filter: brightness(.95); }
.btn.primary { background: var(--primary); color: var(--on-primary); }
.btn.primary:hover { filter: brightness(1.08); background: var(--primary); }
.btn.secondary { background: var(--surface); color: var(--text); }
.btn.ghost { background: transparent; color: var(--text); }
.btn.ghost:hover { background: var(--surface); }
.btn.small { min-height: 36px; padding: 8px 12px; font-size: 13px; }
.btn.icon { width: 44px; padding: 0; }
.btn.icon.on { background: var(--surface); color: var(--primary); }
.btn:disabled { opacity: .5; }
input, textarea { font: 400 16px/1.5 var(--body); background: var(--bg); border: var(--rule); border-radius: var(--r-md); padding: 10px 12px; }
label { font: 600 13px/1.4 var(--body); color: var(--text); }

.card { background: var(--surface); border: 0; border-radius: var(--r-lg); padding: var(--lg); }
.empty { font: 400 16px/1.5 var(--body); }
.login .btn { margin-top: var(--md); }

.exploded { font: 600 clamp(32px, 8vw, 48px)/1.1 var(--display); letter-spacing: -0.02em; margin: var(--lg) 0; }
.exploded .x1, .exploded .x2, .exploded .x3 { font-size: 1em; color: var(--text); background: none; padding: 0; letter-spacing: inherit; }
.paste textarea { border-width: 1px; font-size: 16px; min-height: 120px; }
.section-head { border-top: 0; margin-top: var(--xl); padding-top: 0; }
.section-head h2, .section-head a { transform: none; background: none; padding: 0; }
.section-head h2 { font: 600 24px/1.25 var(--display); }
.section-head a { font: 400 13px var(--body); color: var(--primary); }

.list, .section-head + .list { gap: var(--sm); }
.item { background: var(--surface); border: 0; border-radius: var(--r-lg); padding: var(--md) var(--lg) var(--md) var(--md); transition: background-color .15s; }
.item:hover { background-color: var(--border); }
.item-title { font: 600 17px/1.3 var(--body); letter-spacing: normal; }
.item-meta { font: 400 13px/1.4 var(--body); gap: 2px var(--sm); }
.item-meta .busy { color: var(--primary); }
.item-meta .listened.done { background: none; color: var(--text); padding: 0; font-weight: 600; }
.item-meta .listened.part { color: var(--primary); font-weight: 600; }
.item.heard { background-image: linear-gradient(90deg, color-mix(in srgb, var(--primary) 9%, var(--surface)) var(--p), transparent var(--p)); }
.star { color: var(--primary); }

.filters input[type=search] { border-width: 1px; font-size: 16px; }
.pill { border: var(--rule); border-radius: var(--r-full); background: var(--bg); padding: 6px 12px; font: 400 13px var(--body); }
.pill.on, .pill:nth-child(2).on, .when-row .pill.on, .when-row .pill:nth-child(2).on { background: var(--text); color: var(--bg); border-color: var(--text); }
.when-label { font: 600 13px var(--body); color: var(--text-muted); }
.when-row .pill { padding: 4px 10px; font-size: 13px; }
.chip { border: var(--rule); border-radius: var(--r-full); background: var(--bg); font: 400 13px var(--body); padding: 4px 10px; }
.chips.small .chip { font-size: 13px; padding: 2px 8px; }
.chip small { color: var(--text-muted); font-weight: 400; }
.chip.pinned { background: var(--text); color: var(--bg); border-color: var(--text); }
.chip.pinned small { color: var(--bg); }
.chip.add input { border-radius: var(--r-full); font: 400 13px var(--body); border: 1px dashed var(--text-muted); }
.chev { font: 400 13px var(--body); color: var(--text-muted); }

.doc-head .kicker { background: none; color: var(--text-muted); padding: 0; font: 400 13px var(--body); transform: none; }
.doc-head h1 { font: 600 clamp(32px, 7vw, 48px)/1.1 var(--display); letter-spacing: -0.02em; }
.doc-head .byline { font-weight: 400; color: var(--text-muted); }
.source { font: 400 13px var(--body); }
.transcript { border-top: var(--rule); font: 400 18px/1.6 var(--body); }
.transcript .s.now { background: color-mix(in srgb, var(--primary) 20%, var(--bg)); color: var(--text); border-radius: var(--r-sm); }
.transcript .pin { border: 0; border-radius: var(--r-sm); background: var(--primary); color: var(--on-primary); font: 600 11px var(--body); }
.summary { background: var(--surface); border: 0; border-radius: var(--r-lg); padding: var(--md) var(--lg); }
.summary::before { content: none; }
.summary h2 { font: 600 13px var(--body); color: var(--text-muted); margin: 0 0 var(--sm); }
.summary p { margin: 0; font-size: 16px; }
.summary .sum-s { text-decoration-color: var(--border); text-decoration-thickness: 1px; }
.summary .sum-s:hover { text-decoration-color: var(--primary); }

.player { border-top: var(--rule); }
.times { font: 400 13px var(--mono); }
.note-btn { border: 0; border-radius: var(--r-md); background: var(--surface); color: var(--text); font: 600 15px var(--body); }
.controls button, .speed { font: 600 16px var(--body); }
.controls .play { border: 0; border-radius: var(--r-full); background: var(--primary); color: var(--on-primary); width: 56px; height: 56px; }
.follow, .car-toggle { font: 400 13px var(--body); }

.notes h2 { font: 600 24px/1.25 var(--display); }
.notes h2 .muted { background: none; color: var(--text-muted); transform: none; padding: 0; }
.note { border: 0; border-radius: var(--r-lg); background: var(--surface); padding: var(--md); }
.note-time { background: var(--bg); color: var(--text); border-radius: var(--r-sm); font: 400 13px var(--mono); }
.note-text { font-weight: 400; }
.note-quote, .sheet-quote { border-left: 2px solid var(--border); }
.link { font: 600 13px var(--body); color: var(--primary); text-decoration: none; }
.link:hover { text-decoration: underline; }

.sheet { border-top: 0; border-radius: var(--r-lg) var(--r-lg) 0 0; }
.sheet-head h2 { font: 600 24px/1.25 var(--display); }
.sheet-head h2 span { background: none; color: var(--text-muted); transform: none; font: 400 16px var(--mono); }
.sheet textarea { border-width: 1px; }
.rename-sheet textarea { font: 600 18px/1.3 var(--body); }

.prose h2 { font: 600 24px/1.25 var(--display); }
.prose li::marker { color: var(--text-muted); font-weight: 400; }
.prose code { background: var(--bg); border-radius: var(--r-sm); }
.fold-card > summary:hover .fold-chev { color: var(--primary); }
.prose .topic-list li, .prose .tag-admin li, .prose .update-list li, .prose .topic-review li { border-top: var(--rule); }
.topic-name, .tag-name { font-weight: 600; }
.topic-edit summary, .topic-pending { font: 400 13px var(--body); }
.update-list time, .update-extra-label { font: 600 13px var(--body); color: var(--text-muted); }
.prose .update-list h3 { font: 600 16px/1.4 var(--body); }
.prose .update-list .update-extra { background: var(--bg); border-radius: var(--r-md); }
.update-form textarea { border-radius: var(--r-md); }
.tabs { border-bottom: var(--rule); }
.tabs [role=tab] { font: 400 15px var(--body); border-bottom-width: 2px; margin-bottom: -1px; }
.tabs [role=tab][aria-selected=true] { font-weight: 600; border-bottom-color: var(--primary); }
.help h3 { font: 600 16px/1.4 var(--body); }

.toast { transform: translate(-50%, 20px); border: 0; border-radius: var(--r-md); font: 600 13px var(--body); }
.toast.show { transform: translate(-50%, 0); }
.alert { transform: none; border: 0; border-radius: var(--r-lg); background: var(--bad); color: var(--on-primary); }
.status { border: var(--rule); border-radius: var(--r-md); }
.status.bad { background: var(--bad); border-color: var(--bad); color: var(--on-primary); }
#voice .bar, .working .bar { border: 0; border-radius: var(--r-full); overflow: hidden; height: 8px; }
.engine { border: var(--rule); border-radius: var(--r-full); font: 400 13px var(--body); background: var(--bg); }

.item-del, .item-edit, .update-edit { border: 0; border-radius: var(--r-md); }
.item-del:hover { background: var(--bad); color: var(--on-primary); }
.item-edit:hover, .update-edit:hover { background: var(--primary); color: var(--on-primary); }
.tag-pick { border: 0; border-radius: var(--r-md); background: var(--text); color: var(--bg); font: 600 13px var(--body); padding: 8px 12px; }
.tag-pick:disabled { background: var(--surface); color: var(--text-muted); }
.paste-kind { font: 400 13px var(--body); color: var(--primary); }

.car { background: var(--text); }
.car-note, .car-play, .car-exit { border-radius: var(--r-lg); }
.car-big { font: 600 clamp(40px, 12vw, 80px)/1 var(--display); }
.car-sub, .car-now, .car-exit { font-weight: 600; }
"""

vb_head = """/* Earmark: "VoiceBox" theme (design/voicebox-design.md).
   Magazine-style: massive Archivo Black headlines, stark black on white,
   flat and square, borders doing the structural work. Red is used
   sparingly: the active nav underline, the opening of a headline, hovers. */

@font-face { font-family: "Archivo Black"; font-weight: 100 900; font-display: swap; src: url(/static/fonts/archivo-black-latin-400-normal.woff2) format("woff2"); }
@font-face { font-family: "Work Sans"; font-weight: 100 900; font-display: swap; src: url(/static/fonts/work-sans-latin-wght-normal.woff2) format("woff2"); }
@font-face { font-family: "Space Mono"; font-weight: 400; font-display: swap; src: url(/static/fonts/space-mono-latin-400-normal.woff2) format("woff2"); }
@font-face { font-family: "Space Mono"; font-weight: 700; font-display: swap; src: url(/static/fonts/space-mono-latin-700-normal.woff2) format("woff2"); }

:root {
  --primary: #0a0a0a;
  --on-primary: #fafafa;
  --accent: #0a0a0a;
  --on-accent: #fafafa;
  --red: #ef4444;
  --red-dark: #dc2626;
  --bg: #fafafa;
  --surface: #fafafa;
  --surface-strong: #e5e5e5;
  --border: #0a0a0a;
  --border-subtle: #e5e5e5;
  --border-medium: #d4d4d4;
  --text: #0a0a0a;
  --text-muted: #525252;
  --text-faint: #a3a3a3;
  --bad: #dc2626;

  --display: "Archivo Black", Impact, "Arial Black", sans-serif;
  --body: "Work Sans", -apple-system, "Segoe UI", Helvetica, sans-serif;
  --mono: "Space Mono", "Courier New", Consolas, monospace;

  --sm: 8px; --md: 16px; --lg: 32px;
  --rule: 2px solid var(--border);
  --shadow: none; --shadow-sm: none;

  --paper: var(--bg); --card: var(--surface); --ink: var(--text); --muted: var(--text-muted); --line: var(--border);
  color-scheme: light;
}

"""

vb_tail = FLAT + """
/* ---------- VoiceBox ---------- */
body { font: 400 16px/1.7 var(--body); }
h1, h2 { font-family: var(--display); font-weight: 400; text-transform: none; }
:focus-visible, input:focus, textarea:focus { outline: 2px solid var(--text); outline-offset: 2px; }
::placeholder { color: var(--text-faint); }

.topbar { border-bottom: 2px solid var(--border); }
.brand { font: 400 24px/1 var(--display); letter-spacing: -0.02em; text-transform: none; }
.brand .mark { color: var(--text); }
.topbar nav a { font: 700 12px/1 var(--body); letter-spacing: .12em; border: 0; border-bottom: 3px solid transparent; padding: 10px 8px 7px; }
.topbar nav a.on { background: none; color: var(--text); border-bottom-color: var(--red); }
.topbar nav a:not(.on):hover { border-bottom-color: var(--text); }

.btn { min-height: 44px; padding: 10px 24px; border: 2px solid var(--text); background: transparent; color: var(--text);
  font: 700 14px/1.2 var(--body); letter-spacing: .06em; transition: background-color .12s, color .12s, border-color .12s; }
.btn:hover { background: var(--text); color: var(--bg); }
.btn:active { background: #262626; }
.btn.primary { background: var(--text); color: var(--bg); }
.btn.primary:hover { background: var(--red); border-color: var(--red); }
.btn.primary:active { background: var(--red-dark); border-color: var(--red-dark); }
.btn.secondary { background: transparent; color: var(--text); }
.btn.ghost { border-color: transparent; background: transparent; }
.btn.ghost:hover { color: var(--red); background: transparent; }
.btn.small { min-height: 34px; padding: 6px 16px; font-size: 12px; }
.btn.icon { width: 44px; padding: 0; }
.btn.icon.on { background: var(--text); color: var(--bg); }
.btn:disabled { opacity: .35; cursor: not-allowed; }
.danger .btn { color: var(--bad); border-color: var(--bad); }
.danger .btn:hover { background: var(--bad); color: var(--bg); }
input, textarea { border: 2px solid var(--border-medium); background: var(--bg); font: 400 16px/1.5 var(--body); padding: 8px 14px; }
input:focus, textarea:focus { border-color: var(--text); }
label { font: 700 12px/1.4 var(--body); letter-spacing: .06em; }

.card { background: var(--surface); border: 2px solid var(--border-subtle); padding: 24px; }
.empty { font: 400 22px/1.2 var(--display); text-transform: none; }

.exploded { font: 400 clamp(40px, 11vw, 56px)/1.05 var(--display); letter-spacing: -0.03em; text-transform: none; margin: var(--lg) 0 24px; }
.exploded .x1, .exploded .x2, .exploded .x3 { font-size: 1em; letter-spacing: inherit; padding: 0; background: none; color: var(--text); }
.exploded .x2 { color: var(--red); }
.paste textarea { border-width: 2px; border-color: var(--text); font-size: 18px; }
.section-head { border-top: 4px solid var(--text); padding-top: 10px; margin-top: 48px; }
.section-head h2, .section-head a { transform: none; background: none; padding: 0; }
.section-head h2 { font: 400 24px/1.2 var(--display); text-transform: none; }
.section-head a { font: 700 11px var(--body); letter-spacing: .12em; }

.list, .section-head + .list { gap: 16px; }
.item { border: 2px solid var(--border-subtle); background: var(--surface); padding: 16px 16px 14px; transition: border-color .12s; }
.item:hover { border-color: var(--text); }
.item-title { font: 400 21px/1.15 var(--display); letter-spacing: -0.01em; }
.item-meta { font: 500 12px/1.5 var(--body); letter-spacing: .01em; text-transform: none; gap: 2px 12px; }
.item-meta .busy { color: var(--text); }
.item-meta .listened.done { background: var(--text); color: var(--bg); transform: none; font-weight: 700; text-transform: uppercase; letter-spacing: .06em; font-size: 11px; }
.item-meta .listened.part { color: var(--text); font-weight: 700; }
.item.heard { background-image: linear-gradient(90deg, var(--surface-strong) var(--p), transparent var(--p)); }
.star { color: var(--red); }

.filters input[type=search] { border-color: var(--text); }
.pill { border: 2px solid var(--border-medium); background: transparent; color: var(--text-muted); font: 700 12px var(--body); letter-spacing: .04em; padding: 4px 14px; }
.pill.on, .pill:nth-child(2).on, .when-row .pill.on, .when-row .pill:nth-child(2).on { background: var(--text); color: var(--bg); border-color: var(--text); }
.when-row .pill { padding: 3px 10px; font-size: 11px; }
.when-label { font: 700 11px var(--body); letter-spacing: .12em; color: var(--text); }
.chip { border: 2px solid var(--border-medium); background: transparent; color: var(--text-muted); font: 700 11px var(--body); letter-spacing: .04em; }
.chips.small .chip { border-width: 1px; font-size: 10px; }
.chip small { color: var(--text); }
.chip.pinned { background: var(--text); color: var(--bg); border-color: var(--text); }
.chip.add input { border: 2px dashed var(--border-medium); }
.chev { font: 700 11px var(--body); letter-spacing: .12em; }

.doc-head .kicker { background: none; color: var(--text-muted); padding: 0 0 6px; border-bottom: 3px solid var(--text); font: 700 11px var(--body); letter-spacing: .12em; transform: none; }
.doc-head h1 { font: 400 clamp(32px, 8vw, 48px)/1.08 var(--display); letter-spacing: -0.02em; text-transform: none; }
.doc-head .byline { color: var(--text-muted); font-weight: 500; }
.transcript { border-top: 4px solid var(--text); font: 400 18px/1.7 var(--body); }
.transcript .intro { font-size: 20px; }
.transcript .s.now { background: var(--text); color: var(--bg); }
.transcript .pin { border: 0; background: var(--red); color: var(--bg); font: 700 11px var(--body); }
.summary { border: 0; border-left: 4px solid var(--red); background: var(--surface-strong); padding: 16px 24px; }
.summary::before { content: none; }
.summary h2 { font: 700 11px var(--body); letter-spacing: .12em; color: var(--text); margin: 0 0 8px; }
.summary p { margin: 0; font: italic 400 20px/1.65 var(--body); }
.summary .sum-s { text-decoration-color: var(--border-medium); }
.summary .sum-s:hover { text-decoration-color: var(--text); }

.player { border-top: 2px solid var(--border); }
.times { font: 400 12px var(--mono); }
.note-btn { border: 2px solid var(--text); background: var(--bg); color: var(--text); font: 700 13px var(--body); letter-spacing: .06em; }
.note-btn:hover { background: var(--text); color: var(--bg); }
.controls button, .speed { font: 700 15px var(--body); }
.speed { font-family: var(--mono); }
.controls .play { border: 0; background: var(--text); color: var(--bg); width: 60px; height: 60px; transition: background-color .12s; }
@media (hover: hover) { .controls .play:hover { background: var(--red); } }
.player input[type=range], .follow input { accent-color: var(--text); }
.follow, .car-toggle { font: 700 11px var(--body); letter-spacing: .06em; }

.notes h2 { font: 400 24px/1.2 var(--display); text-transform: none; }
.notes h2 .muted { background: var(--text); color: var(--bg); transform: none; font: 700 13px var(--body); vertical-align: middle; padding: 2px 8px; }
.note { border: 2px solid var(--border-subtle); background: var(--surface); }
.note-time { background: var(--text); color: var(--bg); font: 400 12px var(--mono); }
.note-text { font-weight: 500; }
.note-quote, .sheet-quote { border-left: 4px solid var(--border-medium); }
.link { font: 700 12px var(--body); letter-spacing: .06em; }
.link:hover { color: var(--red); }

.sheet { border-top: 4px solid var(--text); }
.sheet-head h2 { font: 400 24px/1.2 var(--display); text-transform: none; }
.sheet-head h2 span { background: var(--text); color: var(--bg); transform: none; font: 400 14px var(--mono); padding: 2px 6px; vertical-align: middle; }
.sheet textarea { border-width: 2px; }
.rename-sheet textarea { font: 400 20px/1.2 var(--display); }

.prose h2 { font: 400 24px/1.2 var(--display); text-transform: none; }
.prose li::marker { color: var(--text); font-weight: 700; }
.fold-card > summary:hover .fold-chev { color: var(--red); }
.prose .topic-list li, .prose .tag-admin li, .prose .update-list li, .prose .topic-review li { border-top: 1px solid var(--border-subtle); }
.topic-name, .tag-name { font-weight: 600; }
.topic-pending { color: var(--text); }
.update-list time, .update-extra-label { color: var(--text-muted); letter-spacing: .12em; }
.prose .update-list h3 { font: 700 17px/1.3 var(--body); }
.tabs [role=tab] { font: 700 12px var(--body); letter-spacing: .06em; }
.tabs [role=tab] small { color: var(--text-muted); }
.tabs [role=tab][aria-selected=true] { border-bottom-color: var(--red); }
.help h3 { font: 700 11px/1.4 var(--body); letter-spacing: .12em; margin-top: 24px; }

.toast { transform: translate(-50%, 20px); border: 0; font: 700 12px var(--body); letter-spacing: .06em; }
.toast.show { transform: translate(-50%, 0); }
.alert { transform: none; border: 0; border-top: 4px solid var(--red); background: var(--text); color: var(--bg); }
.status { border: 2px solid var(--border-subtle); }
.status.bad { background: #fef2f2; color: var(--bad); border-color: var(--bad); }
#voice .bar { border: 2px solid var(--text); background: var(--bg); }
#voice .bar span, .working .bar span { background: var(--text); }
.working .bar { border: 2px solid var(--text); background: var(--bg); }
.engine { border: 2px solid var(--text); font: 700 11px var(--mono); }
.engine .dot { background: var(--red); }

.item-del, .item-edit, .update-edit { border: 0; }
.item-del:hover { background: var(--bad); color: var(--bg); }
.item-edit:hover, .update-edit:hover { background: var(--text); color: var(--bg); }
@media (hover: hover) { .item-revoice:hover { color: var(--red); } }
.tag-pick { border: 0; background: var(--text); color: var(--bg); font: 700 12px var(--body); letter-spacing: .06em; padding: 9px 14px; }
.tag-pick:hover { background: var(--red); }
.tag-pick:disabled { background: var(--surface-strong); color: var(--text-muted); }
.paste-kind { color: var(--text); font: 700 12px var(--body); letter-spacing: .04em; }

.car { background: var(--text); }
.car-note { background: var(--bg); color: var(--text); }
.car-play { background: #262626; color: var(--bg); }
.car[data-state=listening] .car-note, .car[data-state=saving] .car-note { background: var(--red); color: var(--bg); }
.car-big { font: 400 clamp(44px, 14vw, 96px)/1 var(--display); text-transform: none; }
.car-exit { font: 700 13px var(--body); letter-spacing: .06em; }
"""


def studio_weights(css: str) -> str:
    # two weights only: 400 and 600
    return re.sub(r"(font(?:-weight)?:[^;}]*?)\b(?:500|700|800|900)\b", r"\g<1>600", css)


out = root / "app/static"
(out / "studio.css").write_text(studio_head + studio_weights(common + studio_tail))
(out / "voicebox.css").write_text(vb_head + common + vb_tail)
print("ok", len((out / "studio.css").read_text()), len((out / "voicebox.css").read_text()))
