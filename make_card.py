#!/usr/bin/env python3
"""GameTalk card generator.

Makes a 1080x1350 (4:5) card: artwork on top fading into a near-black band,
a gradient tag pill, a white Montserrat Bold headline and a gradient source line.

Usage:
  python make_card.py --art art.jpg --headline "Forager Kingdoms revealed as a 3D city builder" \
      --tag NEWS --source "Rock Paper Shotgun" --logo assets/sheyplaysgg-logo.png --out out/card.jpg
"""
import argparse
import os
import sys

from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 1080, 1350
BAND_COLOR = (10, 10, 10)
ART_HEIGHT = 960           # artwork area; the fade starts inside it
FADE_START = 740
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_PATH = os.path.join(HERE, "fonts", "Montserrat[wght].ttf")

# tag -> (left colour, right colour). Colours are approximate, taken from the sample card.
TAGS = {
    "NEWS":    ((97, 106, 223), (215, 103, 209)),   # purple -> pink (sample card)
    "REVIEW":  ((255, 140, 66), (235, 64, 82)),     # orange -> red
    "GUIDE":   ((34, 197, 140), (37, 150, 210)),    # green -> blue
    "DEAL":    ((250, 190, 40), (240, 110, 30)),    # yellow -> orange
    "TRAILER": ((235, 64, 82), (200, 60, 190)),     # red -> magenta
    "UPDATE":  ((60, 170, 240), (110, 100, 230)),   # sky -> indigo
    "TIPS":    ((60, 200, 190), (60, 150, 230)),    # teal -> blue
}
SOURCE_GRADIENT = ((107, 123, 232), (217, 103, 201))  # blue-purple -> pink


def font(size, weight="Bold"):
    f = ImageFont.truetype(FONT_PATH, size)
    f.set_variation_by_name(weight)
    return f


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def h_gradient(size, c1, c2):
    w, h = size
    g = Image.new("RGB", (w, h))
    px = g.load()
    for x in range(w):
        c = lerp(c1, c2, x / max(1, w - 1))
        for y in range(h):
            px[x, y] = c
    return g


def cover(img, w, h, focus=0.5):
    """Scale to fill w x h, crop the overflow. focus 0..1 moves the crop horizontally."""
    scale = max(w / img.width, h / img.height)
    nw, nh = round(img.width * scale), round(img.height * scale)
    img = img.resize((nw, nh), Image.LANCZOS)
    left = round((nw - w) * focus)
    top = round((nh - h) * 0.4)
    return img.crop((left, top, left + w, top + h))


def tracked_text_width(draw, text, f, spacing):
    return sum(draw.textlength(ch, font=f) for ch in text) + spacing * (len(text) - 1)


def draw_tracked(draw, xy, text, f, fill, spacing):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=f, fill=fill)
        x += draw.textlength(ch, font=f) + spacing


def wrap_headline(draw, text, max_width, max_lines=3):
    """Pick the largest size where the text fits max_lines, using balanced greedy wrapping."""
    text = " ".join(text.upper().split())
    words = text.split(" ")
    for size in range(80, 41, -2):
        f = font(size, "ExtraBold")
        lines, cur = [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if draw.textlength(trial, font=f) <= max_width:
                cur = trial
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        if len(lines) <= max_lines and all(draw.textlength(l, font=f) <= max_width for l in lines):
            return f, size, balance(draw, words, f, max_width, len(lines))
    f = font(42, "ExtraBold")
    return f, 42, [text]


def balance(draw, words, f, max_width, n_lines):
    """Re-wrap into n_lines lines with similar widths (looks better than greedy)."""
    if n_lines == 1:
        return [" ".join(words)]
    total = draw.textlength(" ".join(words), font=f)
    target = total / n_lines
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if cur and draw.textlength(trial, font=f) > target * 1.08 and len(lines) < n_lines - 1:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    lines.append(cur)
    if any(draw.textlength(l, font=f) > max_width for l in lines):
        # fall back to greedy
        lines, cur = [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if draw.textlength(trial, font=f) <= max_width:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


def make_pill(tag):
    c1, c2 = TAGS[tag]
    f = font(34, "ExtraBold")
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    spacing = 4
    tw = tracked_text_width(probe, tag, f, spacing)
    pw, ph = int(tw + 76), 64
    grad = h_gradient((pw, ph), c1, c2)
    mask = Image.new("L", (pw * 4, ph * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, pw * 4 - 1, ph * 4 - 1), radius=18 * 4, fill=255)
    mask = mask.resize((pw, ph), Image.LANCZOS)
    pill = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    pill.paste(grad, (0, 0), mask)
    # italic-looking label: draw flat, then shear
    label = Image.new("RGBA", (pw + 40, ph), (0, 0, 0, 0))
    d = ImageDraw.Draw(label)
    bbox = f.getbbox("H")
    draw_tracked(d, (20 + (pw - tw) / 2, (ph - (bbox[3] - bbox[1])) / 2 - bbox[1]), tag, f, (255, 255, 255, 255), spacing)
    shear = 0.18
    label = label.transform(label.size, Image.AFFINE, (1, shear, -shear * ph / 2, 0, 1, 0), Image.BICUBIC)
    label = label.crop((20, 0, 20 + pw, ph))
    pill.alpha_composite(label)
    return pill


def circle_logo(path, diameter):
    logo = Image.open(path).convert("RGBA")
    side = min(logo.size)
    logo = logo.crop(((logo.width - side) // 2, (logo.height - side) // 2,
                      (logo.width + side) // 2, (logo.height + side) // 2))
    border = 5
    inner = diameter - border * 2
    logo = logo.resize((inner, inner), Image.LANCZOS)
    big = Image.new("RGBA", (diameter * 4, diameter * 4), (0, 0, 0, 0))
    bd = ImageDraw.Draw(big)
    bd.ellipse((0, 0, diameter * 4 - 1, diameter * 4 - 1), fill=(255, 255, 255, 255))
    bd.ellipse((border * 4, border * 4, (diameter - border) * 4 - 1, (diameter - border) * 4 - 1), fill=(0, 0, 0, 255))
    badge = big.resize((diameter, diameter), Image.LANCZOS)
    m = Image.new("L", (inner * 4, inner * 4), 0)
    ImageDraw.Draw(m).ellipse((0, 0, inner * 4 - 1, inner * 4 - 1), fill=255)
    m = m.resize((inner, inner), Image.LANCZOS)
    alpha = Image.composite(logo.split()[3], Image.new("L", logo.size, 0), m)
    logo.putalpha(alpha)
    badge.alpha_composite(logo, (border, border))
    return badge


def build(art_path, headline, tag, source, logo_path, out_path, focus=0.5):
    tag = tag.upper().strip()
    if tag not in TAGS:
        print(f"Unknown tag {tag!r}, using NEWS", file=sys.stderr)
        tag = "NEWS"

    canvas = Image.new("RGB", (W, H), BAND_COLOR)
    art = cover(Image.open(art_path).convert("RGB"), W, ART_HEIGHT, focus)
    canvas.paste(art, (0, 0))

    # fade artwork into the black band
    fade = Image.new("L", (W, H), 0)
    fp = fade.load()
    for y in range(FADE_START, ART_HEIGHT + 1):
        a = int(255 * ((y - FADE_START) / (ART_HEIGHT - FADE_START)) ** 1.4)
        for x in range(W):
            fp[x, y] = min(255, a)
    for y in range(ART_HEIGHT + 1, H):
        for x in range(W):
            fp[x, y] = 255
    canvas = Image.composite(Image.new("RGB", (W, H), BAND_COLOR), canvas, fade)

    draw = ImageDraw.Draw(canvas)

    # pill + flanking lines
    pill = make_pill(tag)
    pill_y = 846
    px = (W - pill.width) // 2
    canvas.paste(pill, (px, pill_y), pill)
    line_y = pill_y + pill.height // 2
    draw.rectangle((80, line_y - 1, px - 40, line_y + 1), fill=(255, 255, 255))
    draw.rectangle((px + pill.width + 40, line_y - 1, W - 80, line_y + 1), fill=(255, 255, 255))

    # headline
    f, size, lines = wrap_headline(draw, headline, W - 130)
    line_h = int(size * 1.17)
    top, bottom = pill_y + pill.height + 14, 1262
    block = line_h * len(lines) - (line_h - size)
    y = top + max(0, (bottom - top - block) / 2) - 6
    for line in lines:
        w = draw.textlength(line, font=f)
        draw.text(((W - w) / 2, y), line, font=f, fill=(255, 255, 255))
        y += line_h

    # source line (gradient text)
    src = f"GAMETALK | VIA: {source.upper()}" if source else "GAMETALK"
    sf = font(27, "Bold")
    spacing = 3
    sw = int(tracked_text_width(draw, src, sf, spacing)) + 4
    mask = Image.new("L", (sw, 50), 0)
    draw_tracked(ImageDraw.Draw(mask), (0, 4), src, sf, 255, spacing)
    grad = h_gradient((sw, 50), *SOURCE_GRADIENT)
    canvas.paste(grad, ((W - sw) // 2, 1270), mask)

    # logo badge, top right
    if logo_path and os.path.exists(logo_path):
        badge = circle_logo(logo_path, 100)
        canvas.paste(badge, (W - 100 - 38, 38), badge)
    else:
        print("WARNING: logo not found, card made without logo", file=sys.stderr)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    canvas.save(out_path, quality=92, subsampling=0) if out_path.lower().endswith((".jpg", ".jpeg")) else canvas.save(out_path)
    return out_path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--art", required=True)
    ap.add_argument("--headline", required=True)
    ap.add_argument("--tag", default="NEWS")
    ap.add_argument("--source", default="")
    ap.add_argument("--logo", default=os.path.join(HERE, "assets", "sheyplaysgg-logo.png"))
    ap.add_argument("--focus", type=float, default=0.5, help="0=left, 1=right crop position")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    print(build(a.art, a.headline, a.tag, a.source, a.logo, a.out, a.focus))
