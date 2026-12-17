#!/usr/bin/env python3
"""Tralalaz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

0.2.0: the pedal is a 3D object, after the real pitch-shift arpeggiator pedal (briefs/Tralalaz-ref, never shipped):
a satin slate die-cast box on a warm wooden table, a black OLED window, four tact buttons, a frosted white cloud with
four big black knobs and eight touch keys, three chrome footswitches in periwinkle rings. tools/face_paint.py paints
the print, tools/render_pedal.py (Blender) builds the box and the table and writes chassis/pedal.png, chassis/table.png
and chassis/anchors.json; this script only draws the moving parts over the plate (knob pointers, key / tact glow, the
OLED bars, lamps) and the screens beside it.

Our spin, one idea: "it's raining records". The raindrops fall and turn into little 45s (teardrop high, a drop with a
groove ring lower, a tiny record with a label hole at the bottom); the maker's yellow banana mark is our record crate;
TRALALAZ is built from rounded squares; GREASYCRATEZ sits where the maker's name sits.

PEDAL: the face on the left, KNOB PAGES (ours: the pages each big knob steps through on the pedal) as four vertical
Q-Link columns on the right. SEQ: the OLED blown up, eight pixel-bar faders (Q-Link rows). USER: the three user scales
as OLED cards (USER = scales 1 and 2, USER 3 a sub-page: the 4 x 4 Q-Link grid has room for four columns per page).
BENT: tools/bent_board.py + tools/bent_spec.py.

Parameters are found by name in build/params.json; "Seq FX On" is also accepted as "Seq FX Sw" (index 23 either way).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
_HB = os.path.join(os.path.dirname(os.path.dirname(HERE)), "GreasyCratez-Handbook", "shared")
sys.path.insert(0, _HB)
from knob_indent_line import indent_line_strip  # noqa: E402
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402
import bent_spec   # noqa: E402  (registers Tralalaz's storm mask and music-box mascot)

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_PIX = os.path.join(HERE, "fonts", "Silkscreen-Bold.ttf")
FONT_PIXR = os.path.join(HERE, "fonts", "Silkscreen-Regular.ttf")

PN = {}
PINFO = {}


def H(name):
    return "Parameter %d" % PN[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (sampled from the photo)
# ------------------------------------------------------------------------------------------------------------------
SLATE_HI, SLATE_LO = (77, 95, 111), (63, 80, 95)
INK = (66, 98, 106)                 # the dark slate-teal print inside the cloud
WHITE = (240, 244, 248)             # the white print on the slate
CLOUD_HI, CLOUD_LO = (246, 246, 253), (232, 232, 247)
LILAC = (166, 160, 232)
GLASS_TOP, GLASS_BOT = (10, 11, 14), (3, 3, 5)
YEL = (242, 196, 40)
BG_TOP, BG_BOT = (40, 48, 58), (20, 25, 31)
W, HT = 1280, 628
SS = 4
CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)


def font(path, size):
    return ImageFont.truetype(path, size)


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = xx * dx + yy * dy
    t = (p - p.min()) / max(1e-6, p.max() - p.min())
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    arr = c1[None, None, :] + (c2 - c1)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


def glaze(im, shape, box_or_pts, fill, width=0):
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if shape == "ellipse":
        od.ellipse(box_or_pts, fill=fill)
    elif shape == "line":
        od.line(box_or_pts, fill=fill, width=width)
    else:
        od.polygon(box_or_pts, fill=fill)
    return Image.alpha_composite(im, ov)


def soft_shadow(im, shape_box, alpha, blur, shape="ellipse", radius=10):
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(sh)
    if shape == "ellipse":
        sd.ellipse(shape_box, fill=(0, 0, 0, alpha))
    else:
        sd.rounded_rectangle(shape_box, radius=radius, fill=(0, 0, 0, alpha))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))


# ------------------------------------------------------------------------------------------------------------------
# Geometry
# ------------------------------------------------------------------------------------------------------------------
KNOB_CH = 84
KNOB_SZ = 84                         # a face knob's film strip cell (the pointer, and the value over the cap)
KNOB_PARAMS = ["Volume", "Mode", "BPM", "Rotate"]
KEY_SZ = 38
TACT_SZ = 38
STOMPS = ["Seq FX On", "Active", "Tap"]
# status LEDs: name -> (colour, parameter, lit on value 0). Each one is dark when its switch is off and glows when it is
# on, so the face says at a glance what is engaged. The TAP lamp shows that tap tempo is in charge (Clock = Internal);
# Tap itself flips on every press, so it has no on state to show.
LEDS = {"Seq FX On": ("white", "Seq FX On", False), "Active": ("red", "Active", False), "Tap": ("white", "Clock", True),
        "Clock": ("lilac", "Clock", False), "Random": ("lilac", "Random", False)}
LAMP_RGB = {"white": (255, 255, 255), "red": (255, 70, 52), "lilac": (178, 170, 255)}
_OL = ANCH["oled"]                   # the OLED's inner window on the plate: tl, tr, bl, br
OLED_W = _OL[1][0] - _OL[0][0]
OLED_HT = _OL[2][1] - _OL[0][1]
STEP_PARAMS = ["Step %d" % k for k in range(1, 9)]
BAR_W, BAR_H, BAR_FR = 12, int(OLED_HT - 10), 25

# the KNOB PAGES panel
PCOLS = [("VOLUME", ["Volume", "Dry", "Wet", "Option"]),
         ("MODE / SCALE / SFX", ["Mode", "Scale", "Seq FX", "Envelope"]),
         ("BPM / DIV / STEP", ["BPM", "Divide", "Steps", "Rotate"]),
         ("OURS", ["Glide", "Clock", "Random", "Seq FX On"])]
PLABEL = {"Volume": "VOLUME", "Dry": "DRY", "Wet": "WET", "Option": "OPTION", "Mode": "MODE", "Scale": "SCALE",
          "Seq FX": "SEQ FX", "Envelope": "ENVELOPE", "BPM": "BPM", "Divide": "DIVIDE", "Steps": "STEPS",
          "Rotate": "ROTATE", "Glide": "GLIDE", "Clock": "CLOCK", "Random": "RANDOM", "Seq FX On": "SEQ FX ON"}
PKIND = {"Clock": "pseg", "Random": "ptog", "Seq FX On": "ptog"}
PCARD_W, PCARD_X0, PCARD_GAP, PCARD_Y, PCARD_H = 144, 651, 10, 108, 404
PCELL_W, PCELL_H, PCELL_Y0, PPAD = 124, 94, 122, 6
PKNOB = 52

# SEQ
SEQ_CELL_W, SEQ_STRIP_H, SEQ_CELL_H = 122, 300, 372
SEQ_X = [80 + 138 * k for k in range(4)] + [664 + 138 * k for k in range(4)]
SEQ_Y = 92
SEQ_PAD = 8
SEQ_GLASS = (40, 34, 1200, 552)

# USER
UCARD_W, UCARD_H, UCARD_Y = 196, 500, 34
UCARD_X = [230 + 208 * k for k in range(4)] + [22, 230]
URING, UPITCH, UCH, UCW = 70, 112, 104, 176
UCOLS = [("U1", LILAC, "USER 1  1-4"), ("U1", LILAC, "USER 1  5-8"), ("U2", (118, 196, 236), "USER 2  1-4"),
         ("U2", (118, 196, 236), "USER 2  5-8"), ("U3", YEL, "USER 3  1-4"), ("U3", YEL, "USER 3  5-8")]


def ucol_params(ci):
    tag = UCOLS[ci][0]
    base = 1 if ci % 2 == 0 else 5
    return ["%s Note %d" % (tag, base + k) for k in range(4)]


# ------------------------------------------------------------------------------------------------------------------
# Live parts on the rendered pedal (positions from tools/chassis/anchors.json)
# ------------------------------------------------------------------------------------------------------------------
def _vec(a, key):
    return np.array(a[key], float)


def knob_origin(name):
    """Top left of a face knob's cell: centred on the cap's top."""
    t = ANCH["knobs"][name + "_top"]["c"]
    return int(round(t[0] - KNOB_SZ / 2.0)), int(round(t[1] - KNOB_SZ / 2.0))


def knob_strip(name, frames=64, sweep=270.0):
    """The knob's pointer: an engraved off-white line cut into the dome (house asset, GreasyCratez-Handbook
    shared/knob_indent_line.py), drawn in the knob top's own plane from the anchors so it turns in the plate's perspective."""
    a_ = ANCH["knobs"][name]
    t_ = ANCH["knobs"][name + "_top"]
    c, ct = _vec(a_, "c"), _vec(t_, "c")
    ex, ey = _vec(t_, "ex") - ct, _vec(t_, "ey") - ct
    ox, oy = knob_origin(name)
    return indent_line_strip(KNOB_SZ, frames, (ct[0] - ox, ct[1] - oy), ex, ey, sweep=sweep,
                             rho=(0.80, 0.97), width=0.115, drop=(c - ct) * 0.9, depth=1.5)


def _plane_pts(a, rho, ang0=0.0, n=40, sx=1.0):
    c, ex, ey = _vec(a, "c"), _vec(a, "ex") - _vec(a, "c"), _vec(a, "ey") - _vec(a, "c")
    return [tuple(c + ex * rho * sx * math.cos(ang0 + math.tau * k / n) + ey * rho * sx * math.sin(ang0 + math.tau * k / n)) for k in range(n)]


def part_box(a, size):
    c = _vec(a, "c")
    return int(round(c[0] - size / 2.0)), int(round(c[1] - size / 2.0)), size, size


def glow_img(a, size, col, strong=True):
    """A lit touch key / tact: a glow ring round the cap and the cap's top lit in `col` (drawn in the cap's own plane)."""
    ox, oy, _, _ = part_box(a, size)
    big = size * SS
    sc = lambda pts: [((x - ox) * SS, (y - oy) * SS) for x, y in pts]
    gl = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(gl).polygon(sc(_plane_pts(a, 1.28)), fill=rgba(col, 190 if strong else 130))
    im = gl.filter(ImageFilter.GaussianBlur(SS * 3.0))
    top = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    td = ImageDraw.Draw(top)
    td.polygon(sc(_plane_pts(a, 1.02)), fill=rgba(mix(col, (30, 30, 40), 0.35)))
    td.polygon(sc(_plane_pts(a, 0.80)), fill=rgba(col))
    c = _vec(a, "c")
    ex = _vec(a, "ex") - c
    ey = _vec(a, "ey") - c
    hp = [tuple(c - ex * 0.25 + ey * 0.45 + (ex * math.cos(t) * 0.3 + ey * math.sin(t) * 0.18)) for t in np.linspace(0, math.tau, 16)]
    td.polygon(sc(hp), fill=(255, 255, 255, 120))
    im.alpha_composite(top)
    return downsample(im, size, size)


def clear_img(size):
    return Image.new("RGBA", (size, size), (0, 0, 0, 0))


def env_strip(a, size, n=4):
    """The ENVELOPE tact: clear, with a little arc of four dots on the cap; frame k lights dot k."""
    ox, oy, _, _ = part_box(a, size)
    big = size * SS
    c = _vec(a, "c")
    ex = _vec(a, "ex") - c
    ey = _vec(a, "ey") - c
    strip = Image.new("RGBA", (size, size * n), (0, 0, 0, 0))
    for k in range(n):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for i in range(n):
            ang = math.radians(90 - 62 + 124 * i / (n - 1))
            p = c + ex * 0.60 * math.cos(ang) + ey * 0.60 * math.sin(ang)
            r = SS * (1.9 if i == k else 1.5)
            col = rgba(LILAC) if i == k else (92, 104, 122, 255)
            if i == k:
                d.ellipse([(p[0] - ox) * SS - r * 2.2, (p[1] - oy) * SS - r * 2.2, (p[0] - ox) * SS + r * 2.2, (p[1] - oy) * SS + r * 2.2], fill=rgba(LILAC, 90))
            d.ellipse([(p[0] - ox) * SS - r, (p[1] - oy) * SS - r, (p[0] - ox) * SS + r, (p[1] - oy) * SS + r], fill=col)
        strip.paste(downsample(im, size, size), (0, k * size))
    return strip


def lamp_box(name):
    """The lamp's cell: its lens, a little room for the glow that led_glow.py adds."""
    L = ANCH["leds"][name]
    r = math.hypot(L["ex"][0] - L["c"][0], L["ex"][1] - L["c"][1])
    n = int(math.ceil(r * 2.0)) + 6
    return int(round(L["c"][0] - n / 2.0)), int(round(L["c"][1] - n / 2.0)), n, n, r


def led_strip(name, invert=False):
    """Two frames: dark (nothing drawn, the plate's own lens shows) and lit (the lens glows); invert: lit first."""
    x, y, n, _, r = lamp_box(name)
    col = LAMP_RGB[LEDS[name][0]]
    big = n * SS
    c = big / 2
    lit = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(lit)
    rr = r * SS * 1.04
    d.ellipse([c - rr, c - rr, c + rr, c + rr], fill=rgba(col))
    d.ellipse([c - rr * 0.62, c - rr * 0.62, c + rr * 0.62, c + rr * 0.62], fill=rgba(mix(col, (255, 255, 255), 0.55)))
    d.ellipse([c - rr * 0.60, c - rr * 0.78, c - rr * 0.05, c - rr * 0.30], fill=(255, 255, 255, 170))
    frames = [Image.new("RGBA", (n, n), (0, 0, 0, 0)), downsample(lit, n, n)]
    if invert:
        frames.reverse()
    strip = Image.new("RGBA", (n, n * 2), (0, 0, 0, 0))
    for k, f in enumerate(frames):
        strip.paste(f, (0, k * n))
    return strip


def led_key(name):
    return "led_%s_%s.png" % (LEDS[name][0], name.replace(" ", "").lower())


def fs_box(name):
    f = ANCH["footswitch"][name]
    x0, x1 = int(f["left"][0]) - 2, int(f["right"][0]) + 3
    y0, y1 = int(f["top"][1]) - 2, int(f["bottom"][1]) + 3
    return x0, y0, x1 - x0, y1 - y0


def oled_bar_boxes():
    tl, tr, bl, br = (np.array(p) for p in _OL)
    pitch = (OLED_W - 8) / 8.0
    ybot = (bl[1] + br[1]) / 2.0
    return [(int(tl[0] + 4 + k * pitch + (pitch - BAR_W) / 2), int(ybot - BAR_H - 4)) for k in range(8)]


def oled_bar_strip():
    """One OLED bar for a step: frame 0 = Rest (a small open circle), frames 1..24 rise: a white rounded-top outline bar."""
    S = 4
    w, h = BAR_W, BAR_H
    strip = Image.new("RGBA", (w, h * BAR_FR), (0, 0, 0, 0))
    for fi in range(BAR_FR):
        im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        bw = (w - 2) * S
        x0 = (w * S - bw) / 2
        if fi == 0:
            r = 3.6 * S
            d.ellipse([w * S / 2 - r, h * S - r * 2 - S, w * S / 2 + r, h * S - S], outline=(255, 255, 255, 255), width=int(1.4 * S))
        else:
            bh = (10 + (fi - 1) * (h - 12) / 23.0) * S
            top = h * S - bh - S
            d.rounded_rectangle([x0, top, x0 + bw, h * S - S], radius=bw / 2.2, outline=(255, 255, 255, 255), width=int(1.5 * S))
        strip.paste(downsample(im, w, h), (0, fi * h))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# Hardware sprites
# ------------------------------------------------------------------------------------------------------------------
def black_knob_strip(size, frames=64, sweep=270.0):
    """The pedal's big black aluminium knob from above: a dark skirt, a smooth glossy cap with a faint machined top,
    a thin pale pointer. One top-left light, a soft contact shadow."""
    big = size * SS
    c = big / 2
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.43 + SS * 2, c - big * 0.43 + SS * 5, c + big * 0.43 + SS * 2, c + big * 0.43 + SS * 5], fill=(0, 0, 0, 125))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.04)))
    sx, sy, sr = c, c + big * 0.012, big * 0.44
    rr = np.sqrt((xx - sx) ** 2 + (yy - sy) ** 2)
    ang = np.arctan2(yy - sy, xx - sx)
    b = 34 + 22 * np.cos(ang - math.radians(-135)) - 16 * (rr / sr) ** 2
    skirt = np.stack([b * 0.95, b * 1.0, b * 1.08], -1)
    a = np.clip((sr - rr) * 1.5, 0, 1) * 255
    base = Image.alpha_composite(base, Image.fromarray(np.concatenate([np.clip(skirt, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA"))
    cx_, cy_, cr = c, c - big * 0.012, big * 0.385
    rr2 = np.sqrt((xx - cx_) ** 2 + (yy - cy_) ** 2)
    hl = np.clip(1 - np.sqrt((xx - cx_ + cr * 0.42) ** 2 + (yy - cy_ + cr * 0.46) ** 2) / (cr * 1.15), 0, 1) ** 1.7
    rings = 2.2 * np.sin(rr2 / SS * 2.1)                  # the faint machined rings of the top
    shade = 18 + 13 * hl + rings * (rr2 < cr * 0.95)
    cap = np.stack([shade * 0.96, shade, shade * 1.1], -1)
    a2 = np.clip((cr - rr2) * 1.5, 0, 1) * 255
    base = Image.alpha_composite(base, Image.fromarray(np.concatenate([np.clip(cap, 0, 255), a2[..., None]], -1).astype(np.uint8), "RGBA"))
    d = ImageDraw.Draw(base)
    d.ellipse([cx_ - cr, cy_ - cr, cx_ + cr, cy_ + cr], outline=(74, 82, 92, 255), width=int(SS * 1.2))
    base = glaze(base, "ellipse", [cx_ - cr * 0.74, cy_ - cr * 0.9, cx_ + cr * 0.05, cy_ - cr * 0.36], (255, 255, 255, 11))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        an = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        ux, uy = math.cos(an), math.sin(an)
        p0 = (cx_ + ux * cr * 0.80, cy_ + uy * cr * 0.80)
        p1 = (cx_ + ux * cr * 0.95, cy_ + uy * cr * 0.95)
        dd.line([p0, p1], fill=(176, 188, 202, 255), width=int(SS * 2.4))
        for p_ in (p0, p1):
            dd.ellipse([p_[0] - SS * 1.2, p_[1] - SS * 1.2, p_[0] + SS * 1.2, p_[1] + SS * 1.2], fill=(176, 188, 202, 255))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def tog_sprite(on):
    w, h = 64, 34
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2, fill=rgba(LILAC) if on else (190, 198, 210, 255),
                        outline=(120, 116, 190, 255) if on else (130, 142, 156, 255), width=int(SS * 1.5))
    kx = w * SS - h * SS / 2 - SS * 3 if on else h * SS / 2 + SS * 3
    d.ellipse([kx - h * SS * 0.32, h * SS / 2 - h * SS * 0.32, kx + h * SS * 0.32, h * SS / 2 + h * SS * 0.32], fill=(250, 250, 255, 255),
              outline=(90, 100, 118, 255), width=SS)
    return downsample(big, w, h)


def seg_sprite(text, on, w=60, h=34):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    if on:
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2.6, fill=rgba(INK), outline=rgba(INK), width=SS)
    else:
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2.6, fill=(238, 238, 250, 255), outline=(150, 156, 184, 255), width=int(SS * 1.5))
    tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, 17 * SS), (246, 248, 250, 255) if on else rgba(INK), track=SS * 0.8)
    return downsample(big, w, h)


def ring_strip(size, col, frames=64, width=0.17):
    big = size * SS
    c = big / 2
    rr = big / 2 - big * 0.08
    wd = max(2, int(big * width))
    box = [c - rr, c - rr, c + rr, c + rr]
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    track = (84, 92, 120)
    for fi in range(frames):
        v = fi / (frames - 1)
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.arc(box, 135, 405, fill=rgba(track), width=wd)
        for a_ in (135, 405):
            ex, ey = c + (rr - wd / 2) * math.cos(math.radians(a_)), c + (rr - wd / 2) * math.sin(math.radians(a_))
            d.ellipse([ex - wd / 2, ey - wd / 2, ex + wd / 2, ey + wd / 2], fill=rgba(track))
        end = 135 + 270 * v
        if v > 0.004:
            d.arc(box, 135, end, fill=rgba(col), width=wd)
        sx, sy = c + (rr - wd / 2) * math.cos(math.radians(135)), c + (rr - wd / 2) * math.sin(math.radians(135))
        d.ellipse([sx - wd / 2, sy - wd / 2, sx + wd / 2, sy + wd / 2], fill=rgba(col))
        ex, ey = c + (rr - wd / 2) * math.cos(math.radians(end)), c + (rr - wd / 2) * math.sin(math.radians(end))
        d.ellipse([ex - wd / 2, ey - wd / 2, ex + wd / 2, ey + wd / 2], fill=rgba(col))
        d.ellipse([ex - wd * 0.24, ey - wd * 0.24, ex + wd * 0.24, ey + wd * 0.24], fill=(255, 255, 255, 235))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def seq_bar_strip():
    """The big step fader: a pixel-bar on black glass, 25 frames (0 = Rest: an open circle). Travel is the cell's height."""
    w, h = SEQ_CELL_W, SEQ_STRIP_H
    S = 3
    strip = Image.new("RGBA", (w, h * BAR_FR), (0, 0, 0, 0))
    bw = 56
    x0 = (w - bw) / 2
    base_y = h - 6
    top_y = 8
    for fi in range(BAR_FR):
        im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([x0 * S, top_y * S, (x0 + bw) * S, base_y * S], radius=bw * S / 2.2, outline=(96, 104, 150, 70), width=2 * S)
        for t in range(0, 24, 1):                                  # tick marks: one per step of the scale
            ty = base_y - 16 - (base_y - top_y - 30) * t / 23.0
            d.line([((x0 - 10) * S, ty * S), ((x0 - 3) * S, ty * S)], fill=(120, 126, 170, 90 if t % 8 else 150), width=S)
        if fi == 0:
            r = 14
            d.ellipse([(w / 2 - r) * S, (base_y - 2 * r - 4) * S, (w / 2 + r) * S, (base_y - 4) * S], outline=(246, 248, 255, 255), width=int(3 * S))
        else:
            bh = 30 + (fi - 1) * (base_y - top_y - 30) / 23.0
            top = base_y - bh
            d.rounded_rectangle([x0 * S, top * S, (x0 + bw) * S, base_y * S], radius=bw * S / 2.2, fill=(246, 248, 255, 255))
            for yline in np.arange(top + 7, base_y, 7):             # the pixel rows
                d.line([(x0 * S, yline * S), ((x0 + bw) * S, yline * S)], fill=(40, 46, 80, 70), width=S)
            d.rounded_rectangle([(x0 + 6) * S, (top + 4) * S, (x0 + 14) * S, (top + 16) * S], radius=3 * S, fill=(255, 255, 255, 150))
            d.rounded_rectangle([x0 * S, top * S, (x0 + bw) * S, (top + 8) * S], radius=bw * S / 2.2, fill=rgba(LILAC, 140))
        strip.paste(downsample(im, w, h), (0, fi * h))
    return strip


# ------------------------------------------------------------------------------------------------------------------
# Lettering and raindrops
# ------------------------------------------------------------------------------------------------------------------
# ------------------------------------------------------------------------------------------------------------------
# Enclosure, cloud, face
# ------------------------------------------------------------------------------------------------------------------
def enclosure(im, x0, y0, w, h, radius=30, seed=1, rule=True, gaps=()):
    """Satin slate die-cast box: soft shadow, vertical shade, fine grain, a top-left edge light, the thin white rule inside
    the edge (gaps = [(side, a, b)] spans where the rule is interrupted: side 'top' or 'bottom', x range)."""
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 8, x0 + w + 3, y0 + h + 8], radius=radius, fill=(0, 0, 0, 150))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(9)))
    body = np.array(linear(w, h, SLATE_HI, SLATE_LO, 100), np.float32)
    rng = np.random.default_rng(seed)
    body += rng.normal(0, 1.3, (h, w)).astype(np.float32)[..., None]
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    body += (np.exp(-(((xx - w * 0.25) / (w * 0.6)) ** 2 + ((yy - h * 0.05) / (h * 0.55)) ** 2)) * 9)[..., None]
    body_im = Image.fromarray(np.clip(body + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body_im, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=(40, 54, 68, 200), width=2)
    hl = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle([x0 + 2, y0 + 2, x0 + w - 3, y0 + h - 3], radius=radius - 2, outline=(170, 196, 216, 170), width=2)
    hm = Image.new("L", im.size, 0)
    ImageDraw.Draw(hm).polygon([(x0, y0), (x0 + w * 0.8, y0), (x0, y0 + h * 0.6)], fill=255)
    hl.putalpha(ImageChops.multiply(hl.getchannel("A"), hm.filter(ImageFilter.GaussianBlur(40))))
    im.alpha_composite(hl)
    if rule:
        ins = 14
        S = 3
        rl = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
        ImageDraw.Draw(rl).rounded_rectangle([ins * S, ins * S, (w - ins) * S, (h - ins) * S], radius=(radius - 8) * S,
                                             outline=rgba(WHITE), width=int(2.4 * S))
        rd = ImageDraw.Draw(rl)
        for side, a, b in gaps:
            yy_ = (ins if side == "top" else h - ins) * S
            rd.rectangle([(a - x0) * S, yy_ - 4 * S, (b - x0) * S, yy_ + 4 * S], fill=(0, 0, 0, 0))
        rl = downsample(rl, w, h)
        im.alpha_composite(rl, (x0, y0))


# ------------------------------------------------------------------------------------------------------------------
# Panels: KNOB PAGES, glass cards
# ------------------------------------------------------------------------------------------------------------------
def frosted_card(im, x, y, w, h):
    soft_shadow(im, [x + 1, y + 4, x + w + 2, y + h + 6], 100, 5, "rr", 22)
    body = linear(w, h, CLOUD_HI, CLOUD_LO, 100).convert("RGBA")
    mk = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mk).rounded_rectangle([0, 0, w - 1, h - 1], radius=22, fill=255)
    im.paste(body, (x, y), mk)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x, y, x + w - 1, y + h - 1], radius=22, outline=(255, 255, 255, 190), width=2)


def pcard_x(k):
    return PCARD_X0 + k * (PCARD_W + PCARD_GAP)


def pcell_box(ci, r):
    return (pcard_x(ci) + (PCARD_W - PCELL_W) // 2, PCELL_Y0 + r * PCELL_H, PCELL_W, PCELL_H)


def draw_knob_pages(im):
    x, y, w, h = 640, 50, 628, 514
    enclosure(im, x, y, w, h, radius=28, seed=21, rule=False)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (x + w / 2, 72), "KNOB PAGES", font(FONT_SEMI, 21), rgba(WHITE), track=3.2)
    for ci, (title, params) in enumerate(PCOLS):
        cx = pcard_x(ci)
        tracked(d, (cx + PCARD_W / 2, 98), title, font(FONT_SEMI, 15), rgba(WHITE), track=1.2)
        frosted_card(im, cx, PCARD_Y, PCARD_W, PCARD_H)
        d = ImageDraw.Draw(im, "RGBA")
        for r, p in enumerate(params):
            bx, by, bw, bh = pcell_box(ci, r)
            tracked(d, (bx + bw / 2, by + 11), PLABEL[p], font(FONT_SEMI, 16), rgba(INK), track=1.2)
            if r < 3:
                d.line([(bx + 12, by + bh), (bx + bw - 12, by + bh)], fill=(196, 196, 222, 150), width=1)
    tracked(d, (x + w / 2, 534), "the pages each big knob steps through on the pedal", font(FONT_MED, 15), rgba(WHITE, 220), track=0.8)
    tracked(d, (x + w / 2, 553), "OURS is not on the pedal", font(FONT_MED, 15), rgba(WHITE, 190), track=0.8)


def vignette(im, strength=0.34):
    """A soft fall-off toward the corners, so the table reads as lit from above."""
    w, h = im.size
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = np.sqrt(((xx - w * 0.5) / (w * 0.62)) ** 2 + ((yy - h * 0.46) / (h * 0.75)) ** 2)
    m = 1.0 - strength * np.clip(r - 0.55, 0, 1) ** 1.6
    arr = np.asarray(im.convert("RGB"), np.float32) * m[..., None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB").convert("RGBA")


def table_bg():
    return vignette(Image.open(os.path.join(CHASSIS, "table.png")).convert("RGB"))


def draw_pedal_tab():
    im = vignette(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGB"))
    draw_knob_pages(im)
    return im


def glass_card(im, x, y, w, h, title, accent=None, tsize=20):
    soft_shadow(im, [x + 1, y + 5, x + w + 3, y + h + 7], 90, 5, "rr", 14)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x - 4, y - 4, x + w + 4, y + h + 4], radius=17, fill=(40, 54, 68, 255), outline=(110, 134, 154, 255), width=1)
    g = linear(w, h, GLASS_TOP, GLASS_BOT, 100).convert("RGBA")
    mk = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mk).rounded_rectangle([0, 0, w - 1, h - 1], radius=13, fill=255)
    im.paste(g, (x, y), mk)
    gl = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(gl).polygon([(x + 4, y + 4), (x + w * 0.55, y + 4), (x + 4, y + h * 0.42)], fill=(255, 255, 255, 9))
    im.alpha_composite(gl)
    d = ImageDraw.Draw(im, "RGBA")
    d.ellipse([x + 11, y + 11, x + 15, y + 15], fill=(255, 255, 255, 215))
    if accent:
        d.ellipse([x + w - 22, y + 15, x + w - 12, y + 25], fill=rgba(accent))
    tracked(d, (x + w / 2, y + 22), title, font(FONT_PIX, tsize), (248, 250, 254, 255), track=1.0)
    d.line([(x + 10, y + 36), (x + w - 10, y + 36)], fill=(72, 78, 108, 170), width=1)


def slate_page(name_tab):
    im = table_bg()
    enclosure(im, 12, 8, 1256, 612, radius=34, seed=sum(map(ord, name_tab)), rule=False)
    return im


def user_cell(ci, r):
    return (UCARD_X[ci] + 10, UCARD_Y + 48 + r * UPITCH, UCW, UCH)


def draw_user_page(tab, cols):
    im = slate_page(tab)
    d = ImageDraw.Draw(im, "RGBA")
    for ci in cols:
        tag, col, title = UCOLS[ci]
        glass_card(im, UCARD_X[ci], UCARD_Y, UCARD_W, UCARD_H, title, col, tsize=18)
        d = ImageDraw.Draw(im, "RGBA")
        for r in range(4):
            bx, by, bw, bh = user_cell(ci, r)
            base = 1 if ci % 2 == 0 else 5
            tracked(d, (bx + 4 + URING + 8, by + bh / 2 - 17), "NOTE %d" % (base + r), font(FONT_SEMI, 18), rgba(mix(col, (255, 255, 255), 0.35)), track=1.2, anchor="lm")
            if r < 3:
                ly = by + bh + (UPITCH - bh) / 2
                d.line([(bx + 6, ly), (bx + bw - 6, ly)], fill=(40, 44, 62, 150), width=1)
    if tab == "USER 3":
        px, py, pw, ph = 438, UCARD_Y, 1258 - 438, UCARD_H
        frosted_card(im, px, py, pw, ph)
        d = ImageDraw.Draw(im, "RGBA")
        tracked(d, (px + pw / 2, py + 40), "USER SCALES", font(FONT_SEMI, 26), rgba(INK), track=3.0)
        lines = ["Three scales of eight notes of your own.", "", "A step set to a scale slot (1 to 8) plays that note:",
                 "the semitones above the root, from -24 to +19.", "", "Pick a user scale with SCALE: User 1, 2 or 3.",
                 "", "USER 1 and USER 2 are on the page before this one."]
        for k, t in enumerate(lines):
            tracked(d, (px + pw / 2, py + 110 + k * 32), t, font(FONT_MED, 20), rgba(INK), track=0.6)
        for k in range(3):                      # three little records on the card: the three scales
            lab_col = (LILAC, (118, 196, 236), YEL)[k]
            cx_, cy_ = px + pw / 2 + (k - 1) * 90, py + 400
            d.ellipse([cx_ - 28, cy_ - 28, cx_ + 28, cy_ + 28], fill=(30, 36, 46, 255))
            for rr in (22, 16):
                d.ellipse([cx_ - rr, cy_ - rr, cx_ + rr, cy_ + rr], outline=(70, 78, 94, 255), width=1)
            d.ellipse([cx_ - 11, cy_ - 11, cx_ + 11, cy_ + 11], fill=rgba(lab_col))
            d.ellipse([cx_ - 3, cy_ - 3, cx_ + 3, cy_ + 3], fill=(30, 36, 46, 255))
    tracked(d, (640, 596), "TRALALAZ   •   %s   •   GREASYCRATEZ" % tab, font(FONT_SEMI, 15), rgba(WHITE, 200), track=2.4)
    return im


def draw_seq_page():
    im = slate_page("SEQ")
    gx, gy, gw, gh = SEQ_GLASS
    soft_shadow(im, [gx + 1, gy + 6, gx + gw + 3, gy + gh + 8], 110, 6, "rr", 60)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([gx - 4, gy - 4, gx + gw + 4, gy + gh + 4], radius=64, fill=(30, 42, 54, 255))
    g = linear(gw, gh, GLASS_TOP, GLASS_BOT, 100).convert("RGBA")
    mk = Image.new("L", (gw, gh), 0)
    ImageDraw.Draw(mk).rounded_rectangle([0, 0, gw - 1, gh - 1], radius=60, fill=255)
    im.paste(g, (gx, gy), mk)
    arr = np.asarray(im, np.float32).copy()
    sub = arr[gy:gy + gh, gx:gx + gw, :3]
    msk = np.asarray(mk, np.float32)[..., None] / 255
    grid = np.zeros((gh, gw, 1), np.float32)
    grid[::4, :, :] += 1
    grid[:, ::4, :] += 1
    sub += grid * msk * 11
    arr[gy:gy + gh, gx:gx + gw, :3] = sub
    im = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (gx + 56, gy + 28), "SEQUENCE", font(FONT_PIX, 20), (246, 248, 255, 255), track=2.0, anchor="lm")
    tracked(d, (gx + gw - 56, gy + 28), "STEP 1-8", font(FONT_PIXR, 17), rgba(LILAC), track=2.0, anchor="rm")
    d.line([(gx + 40, gy + 46), (gx + gw - 40, gy + 46)], fill=(72, 78, 108, 150), width=1)
    for k, x in enumerate(SEQ_X):
        cx = x + SEQ_CELL_W / 2
        ty = SEQ_Y + SEQ_STRIP_H + 20
        d.rounded_rectangle([cx - 16, ty - 15, cx + 16, ty + 15], radius=7, outline=(120, 128, 176, 255), width=2)
        tracked(d, (cx, ty), str(k + 1), font(FONT_PIX, 22), (246, 248, 255, 255), track=0)
    for cap, x in (("STEPS", 100), ("ROTATE", 470), ("SCALE", 810)):
        tracked(d, (x, 520), cap, font(FONT_PIXR, 17), rgba(LILAC), track=2.0, anchor="lm")
    tracked(d, (640, 604), "TRALALAZ   •   SEQ   •   GREASYCRATEZ", font(FONT_SEMI, 15), rgba(WHITE, 200), track=2.4)
    return im


# ------------------------------------------------------------------------------------------------------------------
# Widgets (one table for the TUI and the previews)
# ------------------------------------------------------------------------------------------------------------------
READ_X = {"Steps": 190, "Rotate": 580, "Scale": 892}


def face_widgets():
    wg = []
    for k, p in enumerate(STEP_PARAMS):
        bx, by = oled_bar_boxes()[k]
        wg.append(dict(kind="oledbar", param=p, x=bx, y=by, w=BAR_W, h=BAR_H))
    for p in KNOB_PARAMS:
        x, y = knob_origin(p)
        wg.append(dict(kind="bigknob", param=p, x=x, y=y, w=KNOB_SZ, h=KNOB_CH, cell="bigknob_%s" % p.lower(),
                       strip="face_%s.png" % p.lower()))
    for k in range(8):
        x, y, w, h = part_box(ANCH["keys"]["Key %d" % (k + 1)], KEY_SZ)
        wg.append(dict(kind="key", param="Key %d" % (k + 1), x=x, y=y, w=w, h=h, on="key_%d_on.png" % (k + 1), off="clear_%d.png" % KEY_SZ))
    x, y, w, h = part_box(ANCH["tacts"]["Clock"], TACT_SZ)
    wg.append(dict(kind="clocktact", param="Clock", x=x - 21, y=y, w=80, h=TACT_SZ + 26))
    x, y, w, h = part_box(ANCH["tacts"]["Random"], TACT_SZ)
    wg.append(dict(kind="tact", param="Random", x=x, y=y, w=w, h=h, on="tact_random_on.png", off="clear_%d.png" % TACT_SZ))
    x, y, w, h = part_box(ANCH["tacts"]["Envelope"], TACT_SZ)
    wg.append(dict(kind="envtact", param="Envelope", x=x - 23, y=y, w=84, h=TACT_SZ + 26))
    for p in STOMPS:
        x, y, w, h = fs_box(p)
        wg.append(dict(kind="stomp", param=p, x=x, y=y, w=w, h=h, on="stomp_clear_%s.png" % p.replace(" ", "").lower(),
                       off="stomp_clear_%s.png" % p.replace(" ", "").lower()))
    for nm, (kind, p, inv) in LEDS.items():
        x, y, w, h, _ = lamp_box(nm)
        wg.append(dict(kind="led", param=p, x=x, y=y, w=w, h=h, key=led_key(nm), inv=inv, name=nm))
    return wg


def panel_widgets():
    wg = []
    for ci, (title, params) in enumerate(PCOLS):
        for r, p in enumerate(params):
            x, y, w, h = pcell_box(ci, r)
            wg.append(dict(kind=PKIND.get(p, "pknob"), param=p, x=x, y=y, w=w, h=h, ci=ci, r=r))
    return wg


def pedal_widgets():
    return face_widgets() + panel_widgets()


def seq_widgets():
    wg = []
    for k, x in enumerate(SEQ_X):
        wg.append(dict(kind="seqbar", param=STEP_PARAMS[k], x=x, y=SEQ_Y, w=SEQ_CELL_W, h=SEQ_CELL_H))
    for p, x in READ_X.items():
        wg.append(dict(kind="readout", param=p, x=x, y=506, w=250, h=28))
    return wg


def user_widgets(cols):
    wg = []
    for ci in cols:
        for r, p in enumerate(ucol_params(ci)):
            x, y, w, h = user_cell(ci, r)
            wg.append(dict(kind="ring", param=p, x=x, y=y, w=w, h=h, ci=ci, r=r))
    return wg


def pad_rect(boxes, pad):
    l = min(b[0] for b in boxes) - pad
    t = min(b[1] for b in boxes) - pad
    r = max(b[0] + b[2] for b in boxes) + pad
    b_ = max(b[1] + b[3] for b in boxes) + pad
    return "%d %d %d %d" % (l, t, r - l, b_ - t)


def pedal_qrects():
    return [pad_rect([pcell_box(ci, r) for r in range(4)], PPAD) for ci in range(4)]


def seq_qrects():
    return [pad_rect([(SEQ_X[k], SEQ_Y, SEQ_CELL_W, SEQ_CELL_H) for k in range(0, 4)], SEQ_PAD),
            pad_rect([(SEQ_X[k], SEQ_Y, SEQ_CELL_W, SEQ_CELL_H) for k in range(4, 8)], SEQ_PAD)]


def user_qrects(cols):
    return [pad_rect([user_cell(ci, r) for r in range(4)], 8) for ci in cols]


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def vlabel(colour, h, x, y, w, hh, just="horizontallyCentred verticallyCentred"):
    return entry("value", "Label", label("Value", argb(colour), float(h), just=just), "%d %d %d %d" % (x, y, w, hh), "No", "Show", "Always")


INK_VAL = (44, 66, 78)


def cell_defs():
    defs = {}
    for p in KNOB_PARAMS:
        kids = [focus_child(KNOB_SZ, KNOB_CH),
                entry("knob", "Knob", knob_filmstrip_data("face_%s.png" % p.lower(), 64), "0 0 %d %d" % (KNOB_SZ, KNOB_SZ), "No", "Show", "Always"),
                vlabel((240, 244, 250), 11, 8, KNOB_SZ // 2 - 10, KNOB_SZ - 16, 20)]
        defs["bigknob_%s" % p.lower()] = component_definition(acts("knob overlay"), kids, "00000000")
    W_, H_ = PCELL_W, PCELL_H
    kx = (W_ - PKNOB) // 2
    kids = [focus_child(W_, H_, INK),
            entry("knob", "Knob", knob_filmstrip_data("panel_knob.png", 64), "%d 21 %d %d" % (kx, PKNOB, PKNOB), "No", "Show", "Always"),
            vlabel(INK_VAL, 17, 0, 73, W_, 21)]
    defs["pknob"] = component_definition(acts("knob overlay"), kids, "00000000")
    kids = [focus_child(W_, H_, INK),
            entry("tog", "Button", button_data("tog_on.png", "tog_off.png", 1, 1), "%d 28 64 34" % ((W_ - 64) // 2), "No", "Show", "Always"),
            vlabel(INK_VAL, 17, 0, 73, W_, 21)]
    defs["ptog"] = component_definition(acts("knob overlay", double_click=False), kids, "00000000")
    kids = [focus_child(W_, H_, INK),
            entry("seg 0", "Button", button_data("seg_int_on.png", "seg_int_off.png", 0, 2), "%d 28 60 34" % (W_ // 2 - 62), "No", "Show", "Always"),
            entry("seg 1", "Button", button_data("seg_mpc_on.png", "seg_mpc_off.png", 1, 2), "%d 28 60 34" % (W_ // 2 + 2), "No", "Show", "Always"),
            vlabel(INK_VAL, 17, 0, 73, W_, 21)]
    defs["pseg"] = component_definition(acts("knob overlay", double_click=False), kids, "00000000")
    kids = [entry("tact", "Button", button_data("clear_%d.png" % TACT_SZ, "clear_%d.png" % TACT_SZ, 1, 1), "21 0 %d %d" % (TACT_SZ, TACT_SZ), "No", "Show", "Always"),
            vlabel(WHITE, 15, 0, TACT_SZ - 2, 80, 22)]
    defs["clocktact"] = component_definition([], kids, "00000000")
    kids = [focus_child(84, TACT_SZ + 26),
            entry("knob", "Knob", knob_filmstrip_data("env_tact.png", 4), "23 0 %d %d" % (TACT_SZ, TACT_SZ), "No", "Show", "Always"),
            vlabel(WHITE, 15, 0, TACT_SZ - 2, 84, 22)]
    defs["envtact"] = component_definition(acts("knob overlay"), kids, "00000000")
    kids = [focus_child(SEQ_CELL_W, SEQ_CELL_H),
            entry("bar", "Knob", knob_filmstrip_data("seq_bar.png", BAR_FR, drag="Vertical"), "0 0 %d %d" % (SEQ_CELL_W, SEQ_STRIP_H), "No", "Show", "Always"),
            vlabel((246, 248, 255), 22, 0, SEQ_STRIP_H + 44, SEQ_CELL_W, 28)]
    defs["seqbar"] = component_definition(acts("knob overlay", double_click=False), kids, "00000000")
    kids = [vlabel((246, 248, 255), 22, 0, 0, 250, 28, just="left verticallyCentred")]
    defs["readout"] = component_definition([], kids, "00000000")
    for tag in ("u1", "u2", "u3"):
        rx, ry = 4, (UCH - URING) // 2
        tx = 4 + URING + 8
        kids = [focus_child(UCW, UCH),
                entry("knob", "Knob", knob_filmstrip_data("ring_%s.png" % tag, 64), "%d %d %d %d" % (rx, ry, URING, URING), "No", "Show", "Always"),
                vlabel((244, 247, 252), 21, tx, UCH // 2 - 4, UCW - tx - 4, 28, just="left verticallyCentred")]
        defs["ring_%s" % tag] = component_definition(acts("knob overlay"), kids, "00000000")
    return defs


CELL_OF = {"pknob": "pknob", "ptog": "ptog", "pseg": "pseg", "clocktact": "clocktact", "envtact": "envtact",
           "seqbar": "seqbar", "readout": "readout"}


def build_tui(tabs_spec, defs_in):
    defs = list(defs_in.items())
    bgc = "ff141a1f"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))

    def children_for(widgets):
        ch = []
        seen = {}
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            bounds = "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"])
            nm = "%s %s" % (p, k)
            seen[nm] = seen.get(nm, 0) + 1
            if seen[nm] > 1:
                nm = "%s %d" % (nm, seen[nm])
            if k == "bigknob":
                ch.append(entry(nm, wd["cell"], obj(("version", 1), ("handleName", "Data")), bounds, "Yes", "Hide", "Always", remap=remap))
            elif k in CELL_OF:
                ch.append(entry(nm, CELL_OF[k], obj(("version", 1), ("handleName", "Data")), bounds, "Yes", "Hide", "Always", remap=remap))
            elif k == "ring":
                ch.append(entry(nm, "ring_%s" % UCOLS[wd["ci"]][0].lower(), obj(("version", 1), ("handleName", "Data")), bounds, "Yes", "Hide", "Always", remap=remap))
            elif k == "key":
                ch.append(entry(nm, "Button", button_data(wd["on"], wd["off"], 1, 1), bounds, "No", "Hide", "Always", remap=remap))
            elif k == "tact":
                ch.append(entry(nm, "Button", button_data(wd["on"], wd["off"], 1, 1), bounds, "No", "Hide", "Always", remap=remap))
            elif k == "stomp":
                ch.append(entry(nm, "Button", button_data(wd["on"], wd["off"], 1, 1), bounds, "No", "Hide", "Always", remap=remap))
            elif k == "led":
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["key"]), ("numFrames", 2), ("handleName", "Data"))
                ch.append(entry(nm + " " + wd["key"], "Image", strip, bounds, "No", "Hide", "Always", remap=remap))
            elif k == "oledbar":
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "oled_bar.png"), ("numFrames", BAR_FR), ("handleName", "Data"))
                ch.append(entry(nm, "Image", strip, bounds, "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    for name, fk, sub, bg, widgets, rects in tabs_spec:
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", sub),
                        ("componentDefinition", component_definition([], children_for(widgets), bgc, bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 3), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    done = set()
    for n, info in PINFO.items():
        chs = info.get("choices")
        if chs and info["index"] not in done:
            done.add(info["index"])
            replacements.append(obj(("key", "Parameter %d" % info["index"]), ("value", list(chs))))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def qmap_cols(cols):
    m = {}
    for c, params in enumerate(cols):
        for r, p in enumerate(params):
            m[13 + c - 4 * r] = PN[p]
    return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))


def qmap_rows(rows):
    m = {}
    for r, params in enumerate(rows):
        for c, p in enumerate(params):
            m[13 + c - 4 * r] = PN[p]
    return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))


PEDAL_COLS = [params for _, params in PCOLS]
SEQ_ROWS = [STEP_PARAMS[:4], STEP_PARAMS[4:]]
USER_A = [ucol_params(c) for c in range(4)]
USER_B = [ucol_params(4), ucol_params(5)]


def build_qlinks():
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(PEDAL_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap_rows(SEQ_ROWS))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(USER_A))),
               obj(("Tab", 3), ("SubTab", 2), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(USER_B))),
               obj(("Tab", 4), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC))))]
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", qmap_cols(PEDAL_COLS)))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Key 3": 1.0, "Active": 1.0, "Seq FX On": 1.0, "Random": 1.0}


def norm_of(p):
    if p in DEMO:
        return DEMO[p]
    return float(PINFO[p].get("default", 0.0))


def text_of(p):
    info = PINFO[p]
    chs = info.get("choices")
    if p in DEMO and chs:
        return chs[int(round(DEMO[p] * (len(chs) - 1)))]
    return info.get("display", "")


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        x, y, w, h = wd["x"], wd["y"], wd["w"], wd["h"]
        nv = norm_of(p)
        txt = text_of(p)

        def fi(n):
            return int(round(nv * (n - 1)))
        if k == "bigknob":
            im.alpha_composite(frame(assets[wd["strip"]], fi(64), 64), (x, y))
            tracked(d, (x + w / 2, y + KNOB_SZ // 2), txt, font(FONT_SEMI, 11), (240, 244, 250, 255), track=0.1)
        elif k == "pknob":
            im.alpha_composite(frame(assets["panel_knob.png"], fi(64), 64), (x + (w - PKNOB) // 2, y + 21))
            tracked(d, (x + w / 2, y + 83), txt, font(FONT_SEMI, 17), rgba(INK_VAL), track=0.2)
        elif k == "ptog":
            im.alpha_composite(assets["tog_on.png" if nv >= 0.5 else "tog_off.png"], (x + (w - 64) // 2, y + 28))
            tracked(d, (x + w / 2, y + 83), txt, font(FONT_SEMI, 17), rgba(INK_VAL), track=0.2)
        elif k == "pseg":
            for i, nm in enumerate(("int", "mpc")):
                on = fi(2) == i
                im.alpha_composite(assets["seg_%s_%s.png" % (nm, "on" if on else "off")], (x + w // 2 - 62 + i * 64, y + 28))
            tracked(d, (x + w / 2, y + 83), txt, font(FONT_SEMI, 17), rgba(INK_VAL), track=0.2)
        elif k == "clocktact":
            tracked(d, (x + w / 2, y + TACT_SZ + 9), txt, font(FONT_SEMI, 15), rgba(WHITE), track=0.2)
        elif k == "tact":
            im.alpha_composite(assets[wd["on"] if nv >= 0.5 else wd["off"]], (x, y))
        elif k == "envtact":
            im.alpha_composite(frame(assets["env_tact.png"], fi(4), 4), (x + 23, y))
            tracked(d, (x + w / 2, y + TACT_SZ + 9), txt, font(FONT_SEMI, 15), rgba(WHITE), track=0.2)
        elif k == "key":
            im.alpha_composite(assets[wd["on"] if nv >= 0.5 else wd["off"]], (x, y))
        elif k == "stomp":
            pass
        elif k == "led":
            im.alpha_composite(frame(assets[wd["key"]], 1 if nv >= 0.5 else 0, 2), (x, y))
        elif k == "oledbar":
            im.alpha_composite(frame(assets["oled_bar.png"], fi(BAR_FR), BAR_FR), (x, y))
        elif k == "seqbar":
            im.alpha_composite(frame(assets["seq_bar.png"], fi(BAR_FR), BAR_FR), (x, y))
            tracked(d, (x + w / 2, y + SEQ_STRIP_H + 58), txt, font(FONT_SEMI, 22), (246, 248, 255, 255), track=0.3)
        elif k == "readout":
            tracked(d, (x, y + h / 2), txt, font(FONT_SEMI, 22), (246, 248, 255, 255), track=0.3, anchor="lm")
        elif k == "ring":
            tag = UCOLS[wd["ci"]][0].lower()
            im.alpha_composite(frame(assets["ring_%s.png" % tag], fi(64), 64), (x + 4, y + (UCH - URING) // 2))
            tracked(d, (x + 4 + URING + 8, y + UCH // 2 - 4 + 14), txt, font(FONT_SEMI, 21), (244, 247, 252, 255), track=0.3, anchor="lm")
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    for p in params:
        PN[p["name"]] = p["index"]
        PINFO[p["name"]] = p
    if "Seq FX On" not in PN:                      # parameter 23 was renamed "Seq FX Sw": same index, same id
        by_index = {p["index"]: p for p in params}
        PN["Seq FX On"] = 23
        PINFO["Seq FX On"] = by_index[23]
    need = set(KNOB_PARAMS) | set(STEP_PARAMS) | set(STOMPS) | {"Clock", "Random", "Envelope", "Steps", "Rotate", "Scale"}
    need |= {"Key %d" % k for k in range(1, 9)}
    for _, ps in PCOLS:
        need |= set(ps)
    for ci in range(6):
        need |= set(ucol_params(ci))
    need |= {c["param"] for c in bent_spec.SPEC["top"] + bent_spec.SPEC["bottom"]}
    missing = sorted(n for n in need if n not in PN)
    if missing:
        sys.exit("make_skin: parameters not in the plugin: %s" % ", ".join(missing))
    exp = {"Volume": 0, "Mode": 4, "BPM": 7, "Rotate": 10, "Step 1": 11, "Clock": 19, "Random": 20, "Envelope": 21, "Active": 22,
           "Seq FX On": 23, "Tap": 24, "Key 1": 25, "U1 Note 1": 33, "Glide": 57, "Grain": 58, "Bend": 65}
    for n, i in exp.items():
        if PN[n] != i:
            sys.exit("make_skin: %s is parameter %d, expected %d" % (n, PN[n], i))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    for p in KNOB_PARAMS:
        save("face_%s.png" % p.lower(), knob_strip(p))
    save("panel_knob.png", black_knob_strip(PKNOB))
    save("clear_%d.png" % KEY_SZ, clear_img(KEY_SZ))
    for k in range(8):
        save("key_%d_on.png" % (k + 1), glow_img(ANCH["keys"]["Key %d" % (k + 1)], KEY_SZ, LILAC))
    save("tact_random_on.png", glow_img(ANCH["tacts"]["Random"], TACT_SZ, LILAC))
    save("env_tact.png", env_strip(ANCH["tacts"]["Envelope"], TACT_SZ))
    for p in STOMPS:
        x, y, w, h = fs_box(p)
        save("stomp_clear_%s.png" % p.replace(" ", "").lower(), Image.new("RGBA", (w, h), (0, 0, 0, 0)))
    for nm, (kind, p, inv) in LEDS.items():
        save(led_key(nm), led_strip(nm, inv))
    save("oled_bar.png", oled_bar_strip())
    save("seq_bar.png", seq_bar_strip())
    save("tog_on.png", tog_sprite(True))
    save("tog_off.png", tog_sprite(False))
    for nm, t in (("int", "INT"), ("mpc", "MPC")):
        save("seg_%s_on.png" % nm, seg_sprite(t, True))
        save("seg_%s_off.png" % nm, seg_sprite(t, False))
    for tag, col in (("u1", LILAC), ("u2", (118, 196, 236)), ("u3", YEL)):
        save("ring_%s.png" % tag, ring_strip(URING, col, 64, 0.15))

    bgs = {"PEDAL": draw_pedal_tab(), "SEQ": draw_seq_page(),
           "USER": draw_user_page("USER", [0, 1, 2, 3]), "USER 3": draw_user_page("USER 3", [4, 5])}
    for n, im in bgs.items():
        im.convert("RGB").save(os.path.join(a.out, "bg_%s.png" % n.lower().replace(" ", "")), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    def bgname(n):
        return "bg_%s.png" % n.lower().replace(" ", "")

    tabs_spec = [("PEDAL", 0, 0, bgname("PEDAL"), pedal_widgets(), pedal_qrects()),
                 ("SEQ", 1, 0, bgname("SEQ"), seq_widgets(), seq_qrects()),
                 ("USER", 2, 0, bgname("USER"), user_widgets([0, 1, 2, 3]), user_qrects([0, 1, 2, 3])),
                 ("USER 3", 2, 1, bgname("USER 3"), user_widgets([4, 5]), user_qrects([4, 5]))]
    tui = build_tui(tabs_spec, cell_defs())
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for old in os.listdir(a.preview):
            if old.startswith("Tralalaz - ") and old.endswith(".png"):
                os.remove(os.path.join(a.preview, old))
        for name, fk, sub, bg, wg, qr in tabs_spec:
            base = bgs[name]
            render_preview(base, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Tralalaz - %s.png" % name))
            render_preview(base, wg, assets).convert("RGB").save(os.path.join(a.preview, "Tralalaz - %s (clean).png" % name))
        page = bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO)
        page.convert("RGB").save(os.path.join(a.preview, "Tralalaz - BENT (clean).png"))
        fr = page.copy()
        fd = ImageDraw.Draw(fr, "RGBA")
        for qr_ in bent_board.qlink_rects():
            x, y, w, h = map(int, qr_.split())
            fd.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
        fr.convert("RGB").save(os.path.join(a.preview, "Tralalaz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
