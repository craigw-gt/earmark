"""Draws the app icons (bookmark with sound bars). Run once; output is committed."""
from pathlib import Path
from PIL import Image, ImageDraw
OUT = Path(__file__).resolve().parent.parent / "app/static/icons"
BG, MARK, BARS = (22, 21, 26), (255, 45, 31), (22, 21, 26)

def draw(size, pad):
    s = 4  # supersample
    W = size * s
    im = Image.new("RGB", (W, W), BG)
    d = ImageDraw.Draw(im)
    inner = W - 2 * pad * s
    x0, y0 = pad * s + inner * 0.22, pad * s + inner * 0.12
    x1, y1 = pad * s + inner * 0.78, pad * s + inner * 0.88
    w, h = x1 - x0, y1 - y0
    d.rounded_rectangle([x0, y0, x1, y1 - h * 0.2], radius=w * 0.08, fill=MARK)
    d.polygon([(x0, y1 - h * 0.25), (x1, y1 - h * 0.25), (x1, y1), (x0 + w / 2, y1 - h * 0.2), (x0, y1)], fill=MARK)
    bw = w * 0.1
    for cx, top, bot in ((0.3, 0.28, 0.5), (0.5, 0.2, 0.58), (0.7, 0.32, 0.46)):
        cxp = x0 + w * cx
        d.rounded_rectangle([cxp - bw / 2, y0 + h * top, cxp + bw / 2, y0 + h * bot], radius=bw / 2, fill=BARS)
    return im.resize((size, size), Image.LANCZOS)

OUT.mkdir(parents=True, exist_ok=True)
draw(192, 0).save(OUT / "icon-192.png")
draw(512, 0).save(OUT / "icon-512.png")
draw(512, 60).save(OUT / "maskable-512.png")
draw(1400, 0).save(OUT / "cover-1400.png")
