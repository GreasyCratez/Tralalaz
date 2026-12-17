"""The Tralalaz face print (0.2.0): the flat artwork that is laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the texture)

After the real pitch-shift arpeggiator pedal (briefs/Tralalaz-ref, never shipped): a satin slate blue-grey face with a
thin white rule inside the edge and tiny jack arrows on the top rule; a black OLED window; a frosted white cloud that
holds the four big knobs and the eight touch keys, with the rounded-square TRALALAZ low in it; raindrops that turn into
little 45s (our spin: "it's raining records"); our record crate where the maker's banana sits; the Greasy.wtf mark.
Everything is drawn from code with fixed seeds. Nothing is traced or copied. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")

SLATE = (72, 92, 108)                                # the enamel (the 3D box uses the same colour)
INK = (66, 98, 106)
WHITE = (240, 244, 248)
CLOUD_HI, CLOUD_LO = (236, 236, 246), (218, 218, 236)
YEL = (242, 196, 40)
W, H = G.FW * K, G.FH * K


def rgba(c, a=255):
    return tuple(c) + (a,)


def font(path, size):
    return ImageFont.truetype(path, int(round(size * K)))


def down(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def tracked(d, uv, text, fnt, fill, track=1.0, anchor="mm"):
    """Letter-spaced text; uv in face units, track in face units."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    tr = track * K
    total = sum(widths) + tr * (len(text) - 1)
    x = uv[0] * K - total / 2 if anchor[0] == "m" else uv[0] * K
    asc, desc = fnt.getmetrics()
    y = uv[1] * K - (asc + desc) / 2 + desc * 0.35
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + tr
    return total / K


def linear(w, h, c1, c2):
    t = np.linspace(0, 1, h, dtype=np.float32)[:, None, None]
    arr = np.array(c1, np.float32)[None, None, :] * (1 - t) + np.array(c2, np.float32)[None, None, :] * t
    return Image.fromarray(np.repeat(np.clip(arr + 0.5, 0, 255).astype(np.uint8), w, axis=1), "RGB")


# ----------------------------------------------------------------------------------------------------------------
GLY = {   # rectangles on an 11 x 15 grid; polygons for the diagonal
    "T": dict(r=[(0, 0, 11, 3), (4, 0, 7, 15)]),
    "R": dict(r=[(0, 0, 11, 3), (0, 0, 3, 15), (8, 0, 11, 8), (0, 6, 9.5, 9), (5.5, 8, 8.5, 11), (8, 10.5, 11, 15)]),
    "A": dict(r=[(0, 0, 11, 3), (0, 0, 3, 15), (8, 0, 11, 15), (0, 7, 11, 10)]),
    "L": dict(r=[(0, 0, 3, 15), (0, 12, 11, 15)]),
    "Z": dict(r=[(0, 0, 11, 3), (0, 12, 11, 15)], p=[[(7.5, 3), (11, 3), (3.5, 12), (0, 12)]]),
}


def wordmark(word, u, col, gap=3):
    """Rounded-square display lettering from rectangles, blurred and thresholded so every corner is round (u = px per grid unit)."""
    S = 4
    cw = 11
    wpx = int((len(word) * (cw + gap) - gap) * u)
    hpx = int(15 * u)
    m = Image.new("L", (wpx * S + 40, hpx * S + 40), 0)
    d = ImageDraw.Draw(m)
    x = 20
    for ch in word:
        g = GLY[ch]
        for (x0, y0, x1, y1) in g["r"]:
            d.rectangle([x + x0 * u * S, 20 + y0 * u * S, x + x1 * u * S, 20 + y1 * u * S], fill=255)
        for pol in g.get("p", []):
            d.polygon([(x + a * u * S, 20 + b * u * S) for a, b in pol], fill=255)
        x += (cw + gap) * u * S
    m = m.filter(ImageFilter.GaussianBlur(u * S * 0.55)).point(lambda v: 255 if v > 128 else int(v * 1.9) if v > 70 else 0)
    m = m.filter(ImageFilter.GaussianBlur(S * 0.5))
    im = Image.new("RGBA", m.size, rgba(col, 0))
    im.putalpha(m)
    return down(im, m.width // S, m.height // S)


def teardrop(d, cx, cy, h, col):
    r = h * 0.335
    cyc = cy + h / 2 - r
    dist = h - r
    th = math.acos(r / dist)
    pts = [(cx, cy - h / 2), (cx + r * math.sin(th), cyc - r * math.cos(th)), (cx - r * math.sin(th), cyc - r * math.cos(th))]
    d.polygon(pts, fill=col)
    d.ellipse([cx - r, cyc - r, cx + r, cyc + r], fill=col)
    return cyc, r


def drop(im, u, v, h, kind):
    """One raindrop, a white print (face units): 0 teardrop, 1 drop with a groove ring, 2 a tiny 45 with a label hole."""
    S = 3
    pad = int((h + 4) * K)
    big = Image.new("RGBA", (pad * 2 * S, pad * 2 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c = pad * S
    white = rgba(WHITE)
    hh = h * K * S
    if kind == 2:
        r = hh * 0.50
        d.ellipse([c - r, c - r, c + r, c + r], fill=white)
        d.ellipse([c - r * 0.2, c - r * 0.2, c + r * 0.2, c + r * 0.2], fill=rgba(SLATE))
    else:
        cyc, r = teardrop(d, c, c, hh, white)
        if kind == 1:
            d.ellipse([c - r * 0.5, cyc - r * 0.5, c + r * 0.5, cyc + r * 0.5], outline=rgba(SLATE, 190), width=int(S * 1.6))
    im.alpha_composite(down(big, pad * 2, pad * 2), (int(u * K - pad), int(v * K - pad)))


def crate_mark(im, u, v, size=34):
    """Our record crate where the maker's banana sits: two records in a slatted crate, the banana's yellow."""
    S = 4
    n = int(size * K)
    big = Image.new("RGBA", (n * S, n * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    k = n * S / 40.0
    dk = (150, 110, 18)
    c = 20 * k
    for ox, oy in ((-5, 4), (3, 1)):
        d.ellipse([c + (ox - 9) * k, (oy + 3) * k, c + (ox + 9) * k, (oy + 21) * k], fill=(236, 186, 34, 255), outline=rgba(dk), width=int(k * 0.8))
        d.ellipse([c + (ox - 2.2) * k, (oy + 10.8) * k, c + (ox + 2.2) * k, (oy + 15.2) * k], fill=(90, 80, 40, 255))
    d.rounded_rectangle([c - 15 * k, 20 * k, c + 15 * k, 35 * k], radius=2 * k, fill=rgba(YEL), outline=rgba(dk), width=int(k * 0.9))
    for yy in (25, 30):
        d.line([(c - 15 * k, yy * k), (c + 15 * k, yy * k)], fill=rgba(dk), width=int(k * 0.8))
    im.alpha_composite(down(big, n, n), (int(u * K - n / 2), int(v * K - n / 2)))


def cloud_mask():
    S = 2
    m = Image.new("L", (W * S, H * S), 0)
    d = ImageDraw.Draw(m)

    def pt(px, py):
        u, v = G.P(px, py)
        return u * K * S, v * K * S
    (x0, y0), (x1, y1) = pt(53, 154), pt(452, 284)
    d.rounded_rectangle([x0, y0, x1, y1], radius=24 * K * S, fill=255)
    lx, _ = pt(126, 0)
    rx, _ = pt(380, 0)
    d.rectangle([lx, pt(0, 270)[1], rx, pt(0, 296)[1]], fill=255)
    for px, py in [(139, 295), (176, 304), (214, 306), (252, 307), (290, 306), (328, 304), (366, 295)]:
        cx, cy = pt(px, py)
        r = 18.2 * K * S
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return down(m, W, H)


def main():
    rng = np.random.default_rng(7)
    # satin powder coat: the enamel plus a very fine grain
    base = np.empty((H, W, 3), np.float32)
    base[:] = SLATE
    base += rng.normal(0, 1.1, (H, W)).astype(np.float32)[..., None]
    im = Image.fromarray(np.clip(base + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")

    # the thin white rule inside the edge, interrupted where the jack arrows and symbols sit
    ins = 11
    S = 2
    rl = Image.new("RGBA", (W * S, H * S), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rl)
    rd.rounded_rectangle([ins * K * S, ins * K * S, (G.FW - ins) * K * S, (G.FH - ins) * K * S], radius=19 * K * S,
                         outline=rgba(WHITE), width=int(1.9 * K * S))
    for px in (127, 231, 310, 425):
        u = px - G.OX
        rd.rectangle([(u - 13) * K * S, (ins - 4) * K * S, (u + 13) * K * S, (ins + 4) * K * S], fill=(0, 0, 0, 0))
    im.alpha_composite(down(rl, W, H))
    d = ImageDraw.Draw(im, "RGBA")
    ty = ins
    w_ = rgba(WHITE)
    ax = (127 - G.OX) * K
    d.polygon([(ax - 6 * K / 1.2, (ty + 3.5) * K), (ax + 6 * K / 1.2, (ty + 3.5) * K), (ax, (ty - 5) * K)], fill=w_)
    ax = (425 - G.OX) * K
    d.polygon([(ax - 6 * K / 1.2, (ty - 3.5) * K), (ax + 6 * K / 1.2, (ty - 3.5) * K), (ax, (ty + 5) * K)], fill=w_)
    mx = (231 - G.OX) * K
    d.ellipse([mx - 7.2 * K, (ty - 7.2) * K, mx + 7.2 * K, (ty + 7.2) * K], outline=w_, width=int(1.6 * K))
    for k in range(5):
        a = math.radians(180 + 45 * k)
        px_, py_ = mx + 4.4 * K * math.cos(a), (ty + 3) * K + 4.4 * K * math.sin(a)
        d.ellipse([px_ - 1.1 * K, py_ - 1.1 * K, px_ + 1.1 * K, py_ + 1.1 * K], fill=w_)
    ex = (310 - G.OX) * K
    d.line([(ex - 7 * K, (ty - 2) * K), (ex + 7 * K, (ty + 2) * K)], fill=w_, width=int(2.2 * K))
    d.line([(ex - 7 * K, (ty + 3) * K), (ex + 7 * K, (ty - 1) * K)], fill=w_, width=int(2.2 * K))

    crate_mark(im, 31, 33)

    # the OLED window: black glass in a thin dark rim (the live bars are drawn by the skin)
    ox0, oy0, ox1, oy1 = [v * K for v in G.OLED_OUT]
    d.rounded_rectangle([ox0 - 2.2 * K, oy0 - 2.2 * K, ox1 + 2.2 * K, oy1 + 2.2 * K], radius=46 * K, fill=(30, 42, 54, 255))
    d.rounded_rectangle([ox0, oy0, ox1, oy1], radius=44 * K, fill=(5, 5, 7, 255))
    gl = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(gl).polygon([(ox0 + 9 * K, oy0 + 7 * K), (ox0 + (ox1 - ox0) * 0.55, oy0 + 7 * K), (ox0 + 9 * K, oy0 + (oy1 - oy0) * 0.5)],
                               fill=(255, 255, 255, 0))
    im.alpha_composite(gl)

    # tact recesses and captions
    d = ImageDraw.Draw(im, "RGBA")
    for name, (u, v) in G.TACTS.items():
        r = (G.TACT_R + 3.2) * K
        d.ellipse([u * K - r, v * K - r, u * K + r, v * K + r], fill=(52, 66, 80, 255))
    lab = font(FONT_SEMI, 12.2)
    for txt, (px, py) in (("CLOCK", (308, 73)), ("RANDOM", (367, 100)), ("ENVELOPE", (424, 73)), ("PATCH / BANK", (250, 94)), ("SAVE", (250, 105))):
        u, v = G.P(px, py)
        tracked(d, (u, v), txt, lab, rgba(WHITE), track=0.6)

    # the cloud
    m = cloud_mask()
    sh = Image.new("RGBA", im.size, (20, 32, 44, 0))
    sh.putalpha(m.point(lambda v: int(v * 0.32)))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(2.6 * K)), (int(0.8 * K), int(3.2 * K)))
    glow = Image.new("RGBA", im.size, (214, 218, 255, 0))
    glow.putalpha(m.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(2.4 * K)).point(lambda v: int(v * 0.30)))
    im.alpha_composite(glow)
    body = linear(W, H, CLOUD_HI, CLOUD_LO).convert("RGBA")
    # a soft sheen across the top-left of the frosted panel
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    sheen = np.exp(-(((xx - W * 0.28) / (W * 0.42)) ** 2 + ((yy - H * 0.30) / (H * 0.18)) ** 2)) * 7
    barr = np.asarray(body, np.float32).copy()
    barr[..., :3] += sheen[..., None]
    barr += rng.normal(0, 0.8, (H, W, 1)).astype(np.float32)
    body = Image.fromarray(np.clip(barr, 0, 255).astype(np.uint8), "RGBA")
    body.putalpha(m)
    im.alpha_composite(body)
    edge = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(5)))
    rim = Image.new("RGBA", im.size, (255, 255, 255, 0))
    rim.putalpha(edge.point(lambda v: int(v * 0.85)))
    im.alpha_composite(rim.filter(ImageFilter.GaussianBlur(1.0)))
    lo = Image.new("RGBA", im.size, (166, 168, 212, 0))
    lo.putalpha(ImageChops.subtract(m.filter(ImageFilter.MaxFilter(3)), m).point(lambda v: int(v * 0.5)))
    im.alpha_composite(lo)

    # key recesses (the touch keys sit in them), knob captions
    d = ImageDraw.Draw(im, "RGBA")
    for name, (u, v) in G.KEYS.items():
        r = (G.KEY_R + 2.6) * K
        d.ellipse([u * K - r, v * K - r, u * K + r, v * K + r], fill=(206, 206, 230, 255))
    cap = font(FONT_MED, 11.9)
    for p, cp in zip(G.KNOB_PARAMS, ("VOLUME", "MODE/SCALE/SFX", "BPM/DIV/STEP", "SEQUENCE")):
        tracked(d, (G.KNOBS[p][0], 233.5 - G.OY), cp, cap, rgba(INK), track=-0.2)

    # the wordmark, with a faint highlight under it
    wm = wordmark("TRALALAZ", 1.046 * K, INK)
    hi = wordmark("TRALALAZ", 1.046 * K, (255, 255, 255))
    hi.putalpha(hi.getchannel("A").point(lambda v: v // 2))
    cx, cy = G.P(258, 293)
    im.alpha_composite(hi, (int(cx * K - wm.width / 2 + 1.2 * K), int(cy * K - wm.height / 2 + 1.2 * K)))
    im.alpha_composite(wm, (int(cx * K - wm.width / 2), int(cy * K - wm.height / 2)))

    # footswitch captions, the stomp collars, the Greasy.wtf mark, the raindrops
    d = ImageDraw.Draw(im, "RGBA")
    for txt, px, py in (("SEQUENCE FX", 63, 363), ("TAP", 438, 358), ("PATCH / BANK", 438, 370)):
        u, v = G.P(px, py)
        tracked(d, (u, v), txt, lab, rgba(WHITE), track=0.2)
    mw = 84
    mk = gc_mark.mask(int(mw * K))
    ink = Image.new("RGBA", mk.size, rgba(WHITE))
    ink.putalpha(mk)
    mu, mv = G.P(152, 398)
    im.alpha_composite(ink, (int(mu * K - mk.width / 2), int(mv * K - mk.height / 2)))
    for px, py, hh in ((114, 322, 17), (400, 322, 15), (177, 351, 17), (369, 352, 27), (307, 381, 15), (338, 399, 16)):
        kind = 0 if py < 335 else (1 if py < 372 else 2)
        u, v = G.P(px, py)
        drop(im, u, v, hh, kind)

    out = os.path.join(HERE, "chassis", "face.png")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    im.convert("RGB").save(out, optimize=True)
    print("face_paint: %s (%d x %d)" % (out, W, H))


if __name__ == "__main__":
    main()
