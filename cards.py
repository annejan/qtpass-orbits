#!/usr/bin/env python3
"""Draw the title and chapter cards as transparent PNGs for finish.sh.

cards.py WIDTH HEIGHT OUTDIR  -> OUTDIR/card_NN.png + OUTDIR/cards.txt
(cards.txt: one "file start duration fade-out-at" line per card, seconds)
and the commit log for the lower left corner, one strip per frame:
OUTDIR/log_NNNN.png + OUTDIR/log.txt ("pattern x y").
"""
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

import os

HERE = os.path.dirname(os.path.abspath(__file__))
LATO = os.path.join(HERE, "assets", "fonts")  # Lato 2.015, SIL OFL 1.1
BIG_FACE = f"{LATO}/Lato-Light.ttf"
SMALL_FACE = f"{LATO}/Lato-Regular.ttf"
LOGO = os.path.join(HERE, "assets", "qtpass-logo.png")
INK = (232, 240, 248, 255)

sys.path.insert(0, HERE)
import timeline  # noqa: E402

# (start, end, layout, big line, small line), timed to the film's clock
CARDS = timeline.cards()


def tracked(draw, xy, text, font, tracking):
    """Draw text with extra letter spacing; return its width."""
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=INK)
        x += draw.textlength(ch, font=font) + tracking
    return x - xy[0] - tracking


def width_of(draw, text, font, tracking):
    return sum(draw.textlength(c, font=font) for c in text) + tracking * (len(text) - 1)


def card(w, h, layout, big, small):
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    centre = layout == "centre"
    bsize = int(h * (0.12 if centre else 0.075))
    ssize = int(h * (0.036 if centre else 0.032))
    bf = ImageFont.truetype(BIG_FACE, bsize)
    sf = ImageFont.truetype(SMALL_FACE, ssize)
    btrack = bsize * (0.03 if centre else 0.02)
    strack = ssize * 0.1
    if centre:
        lh = int(h * 0.2)
        logo = Image.open(LOGO).convert("RGBA").resize((lh, lh), Image.LANCZOS)
        img.alpha_composite(logo, ((w - lh) // 2, int(h * 0.15)))
        by = int(h * 0.37)
        bx = (w - width_of(d, big, bf, btrack)) / 2
        sx = (w - width_of(d, small, sf, strack)) / 2
        sy = by + int(bsize * 1.35)
    else:
        bx, by = int(w * 0.06), int(h * 0.1)
        sx, sy = bx + int(bsize * 0.04), by + int(bsize * 1.25)
    tracked(d, (bx, by), big, bf, btrack)
    tracked(d, (sx, sy), small, sf, strack)
    # soft shadow under the type
    alpha = img.getchannel("A").filter(ImageFilter.GaussianBlur(h * 0.006))
    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    shadow.putalpha(alpha.point(lambda v: int(v * 0.5)))
    return Image.alpha_composite(shadow, img)


def translated(cards):
    """The cards in CARDS_LANG (cards/<lang>.json), when it is set: same
    times and layout, other words. {classes} and {lines} are filled in."""
    lang = os.environ.get("CARDS_LANG")
    if not lang:
        return cards
    import json
    words = json.load(open(os.path.join(HERE, "cards", f"{lang}.json")))["cards"]
    if len(words) != len(cards):
        sys.exit(f"cards/{lang}.json has {len(words)} cards, the film {len(cards)}")
    last = timeline.S.SIZES[-1]
    # thousands with a no-break space, as most of Europe writes them
    fill = {"classes": len(last), "lines": f"{sum(last.values()):,}".replace(",", "\u00a0")}
    return [(t0, t1, layout, big.format(**fill), small.format(**fill))
            for (t0, t1, layout, _, _), (big, small) in zip(cards, words)]


# ---------------------------------------------------------------- the log
LOG_ROWS = 4      # lines on screen at once
LOG_LIFE = 5.5    # seconds a line stays


def log_row(w, lh, size, head, msg):
    """One line of the log: who split off whom, and what the commit said."""
    img = Image.new("RGBA", (w, lh), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    hf = ImageFont.truetype(SMALL_FACE, size)
    mf = ImageFont.truetype(BIG_FACE, size)
    y = (lh - size) // 2 - int(size * 0.12)
    d.text((0, y), head, font=hf, fill=INK)
    x = d.textlength(head, font=hf) + size * 0.8
    if msg:
        if x + d.textlength(msg, font=mf) > w:
            while msg and x + d.textlength(msg + "…”", font=mf) > w:
                msg = msg[:-1]
            msg = msg.rstrip() + "…”"
        d.text((x, y), msg, font=mf, fill=(*INK[:3], 190))
    alpha = img.getchannel("A").filter(ImageFilter.GaussianBlur(size * 0.18))
    shadow = Image.new("RGBA", (w, lh), (0, 0, 0, 0))
    shadow.putalpha(alpha.point(lambda v: int(v * 0.6)))
    return Image.alpha_composite(shadow, img)


def log_strips(w, h, out):
    """The log scrolls: a new line comes in at the bottom and pushes the
    older ones up and out."""
    fps = timeline.FPS
    lh, size = int(h * 0.044), int(h * 0.027)
    sw, sh = int(w * 0.7), lh * (LOG_ROWS + 1)
    rows = [(f, log_row(sw, lh, size, head, msg)) for f, head, msg in timeline.log()]

    def ease(u):
        u = min(max(u, 0.0), 1.0)
        return u * u * (3 - 2 * u)

    for frame in range(1, timeline.FRAMES + 1):
        strip = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        for n, (f, img) in enumerate(rows):
            age = (frame - f) / fps
            if not 0 <= age < LOG_LIFE:
                continue
            up = sum(ease((frame - g) / (0.3 * fps)) for g, _ in rows[n + 1:] if g <= frame)
            a = ease(age / 0.35) * ease(LOG_LIFE - age) * ease(LOG_ROWS - up) * (1 - 0.15 * min(up, 3))
            if a <= 0.01:
                continue
            row = img.copy()
            row.putalpha(img.getchannel("A").point(lambda v: int(v * a)))
            strip.alpha_composite(row, (0, int(sh - lh * (1 + up))))
        strip.save(f"{out}/log_{frame:04d}.png", compress_level=1)
    open(f"{out}/log.txt", "w").write(
        f"{out}/log_%04d.png {int(w * 0.06)} {h - int(h * 0.075) - sh}\n")


def main():
    w, h, out = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    log_strips(w, h, out)
    lines = []
    for i, (t0, t1, layout, big, small) in enumerate(translated(CARDS)):
        path = f"{out}/card_{i:02d}.png"
        card(w, h, layout, big, small).save(path)
        lines.append(f"{path} {t0} {t1 - t0:g} {t1 - t0 - 0.9:g}")
    open(f"{out}/cards.txt", "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
