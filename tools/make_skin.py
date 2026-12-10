#!/usr/bin/env python3
"""Tralalaz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The face follows the real pitch-shift arpeggiator pedal (briefs/Tralalaz-ref/photo_front.png): a satin slate blue-grey
die-cast box with a thin white rule just inside the edge and tiny jack arrows on the top rule; a black OLED window with
white rounded pixel bars; four small black tact buttons; a frosted white cloud holding four big black aluminium knobs
and a row of eight black touch keys; the rounded-square wordmark low in the cloud; three round chrome footswitches with
lilac ring nuts, a small red LED over the centre one; white raindrops under the cloud.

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
K = 1.262                           # photo pixels -> screen pixels (the photo's box is 485 px wide)
FACE_X, FACE_Y, FACE_W, FACE_H = 12, 50, 612, 514


def F(px, py):
    return (FACE_X + (px - 8) * K, FACE_Y + (py - 21) * K)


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


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def metal(big, cx, cy, r, base=168, amp=70, lobes=2, rot=-35.0, spin=True, seed=1, tint=(1.0, 1.0, 1.02)):
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    b = base + amp * np.cos(lobes * (ang - math.radians(rot)))
    b += 22 * np.cos(ang - math.radians(-135))
    if spin:
        rng = np.random.default_rng(seed)
        rings = rng.normal(0, 1, 4096).astype(np.float32)
        idx = np.clip((rr / max(r, 1) * 4000).astype(np.int32), 0, 4095)
        b += 7 * rings[idx]
    b = np.clip(b, 0, 255)
    rgb = np.stack([b * tint[0], b * tint[1], b * tint[2]], -1)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    return Image.fromarray(np.concatenate([np.clip(rgb, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA")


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
KNOB_PHOTO = [(123, 193), (208, 193), (294, 193), (380, 193)]
KNOB_SZ = 92
KNOB_PARAMS = ["Volume", "Mode", "BPM", "Rotate"]
KNOB_CAPS = ["VOLUME", "MODE/SCALE/SFX", "BPM/DIV/STEP", "SEQUENCE"]
KEY_PHOTO = [(132 + 34.65 * k, 260) for k in range(8)]
KEY_SZ = 40
TACTS = {"Patch": (250, 127), "Clock": (308, 99), "Random": (367, 127), "Envelope": (424, 98)}
TACT_SZ = 40
STOMPS = {"Seq FX On": (55, 319), "Active": (251, 383), "Tap": (447, 319)}
STOMP_SZ = 90
# status LEDs: name -> (photo x, photo y, size, colour, parameter, lit on value 0). Each one is dark when its switch is
# off and glows when it is on, so the face says at a glance what is engaged. The TAP lamp shows that tap tempo is in
# charge (Clock = Internal); Tap itself flips on every press, so it has no on state to show.
LEDS = {"Seq FX On": (55, 389, 30, "white", "Seq FX On", False), "Active": (250, 340, 30, "red", "Active", False),
        "Tap": (447, 388, 30, "white", "Clock", True),
        "Clock": (330, 88, 24, "lilac", "Clock", False), "Random": (389, 116, 24, "lilac", "Random", False)}
OLED_OUT = (50, 51, 198, 146)
OLED_IN = (77, 70, 174, 127)
STEP_PARAMS = ["Step %d" % k for k in range(1, 9)]
BAR_W, BAR_H, BAR_FR = 15, 76, 25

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


def tact_sprite(size, lit=False, pips=None):
    """A small black round tact button from above: a contact shadow, a matte cap, a pale rim light at the top left.
    lit: a lilac glow ring (the lamp); pips: (count, lit index) a tiny arc of dots above it (the envelope's step)."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    cy = c + (big * 0.06 if pips else 0)
    r = big * 0.40
    if lit:
        gl = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse([c - r * 1.35, cy - r * 1.35, c + r * 1.35, cy + r * 1.35], fill=rgba(LILAC, 170))
        im = Image.alpha_composite(im, gl.filter(ImageFilter.GaussianBlur(big * 0.05)))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - r + SS * 2, cy - r + SS * 4, c + r + SS * 2, cy + r + SS * 4], fill=(10, 18, 30, 140))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 2.5)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - r - SS * 1.3, cy - r - SS * 1.3, c + r + SS * 1.3, cy + r + SS * 1.3], fill=(52, 66, 80, 255))      # the recess
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    rr = np.sqrt((xx - c) ** 2 + (yy - cy) ** 2)
    hl = np.clip(1 - np.sqrt((xx - c + r * 0.4) ** 2 + (yy - cy + r * 0.45) ** 2) / (r * 1.2), 0, 1) ** 1.6
    sh_ = 15 + 20 * hl
    cap = np.stack([sh_ * 0.96, sh_, sh_ * 1.08], -1)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    im = Image.alpha_composite(im, Image.fromarray(np.concatenate([np.clip(cap, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA"))
    d = ImageDraw.Draw(im)
    d.ellipse([c - r, cy - r, c + r, cy + r], outline=rgba(LILAC, 255) if lit else (70, 80, 92, 255), width=int(SS * (1.6 if lit else 1.0)))
    if pips:
        n, li = pips
        for k in range(n):
            ang = math.radians(-90 - 50 + 100 * k / (n - 1))
            px, py = c + math.cos(ang) * big * 0.36, cy + math.sin(ang) * big * 0.40 - big * 0.02
            d.ellipse([px - SS * 1.7, py - SS * 1.7, px + SS * 1.7, py + SS * 1.7],
                      fill=rgba(LILAC) if k == li else (40, 52, 64, 255))
    return downsample(im, size, size)


def key_sprite(size, lit):
    """A black round touch key: a dark graphite disc with a pale rim; lit it glows lilac-white."""
    big = size * SS
    c = big / 2
    r = big * 0.39
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if lit:
        gl = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(gl).ellipse([c - r * 1.3, c - r * 1.3, c + r * 1.3, c + r * 1.3], fill=rgba(LILAC, 200))
        im = Image.alpha_composite(im, gl.filter(ImageFilter.GaussianBlur(big * 0.05)))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - r + SS, c - r + SS * 3, c + r + SS, c + r + SS * 3], fill=(60, 60, 90, 120))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 2)))
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    rr = np.sqrt((xx - c) ** 2 + (yy - c) ** 2)
    hl = np.clip(1 - np.sqrt((xx - c + r * 0.4) ** 2 + (yy - c + r * 0.45) ** 2) / (r * 1.3), 0, 1) ** 1.5
    if lit:
        base = np.stack([150 + 60 * hl, 146 + 62 * hl, 220 + 30 * hl], -1)
        edge = (236, 234, 255, 255)
    else:
        sh_ = 44 + 18 * hl
        base = np.stack([sh_ * 0.97, sh_, sh_ * 1.05], -1)
        edge = (30, 34, 40, 255)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    im = Image.alpha_composite(im, Image.fromarray(np.concatenate([np.clip(base, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA"))
    ImageDraw.Draw(im).ellipse([c - r, c - r, c + r, c + r], outline=edge, width=int(SS * 1.1))
    return downsample(im, size, size)


def stomp(size=STOMP_SZ, pressed=False):
    """Footswitch from above, as in the photo: a periwinkle ring, a chrome hex nut on it, a washer, a light-grey cap."""
    big = size * SS
    c = big / 2
    B = big * 0.80
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - B * 0.5 + SS * 3, c - B * 0.5 + SS * 6, c + B * 0.5 + SS * 3, c + B * 0.5 + SS * 6], fill=(0, 0, 0, 130))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(B * 0.035)))
    ring = metal(big, c, c, B * 0.5, base=170, amp=26, lobes=2, rot=-40, spin=False, tint=(0.93, 0.92, 1.12))
    im = Image.alpha_composite(im, ring)
    d = ImageDraw.Draw(im)
    d.ellipse([c - B * 0.5, c - B * 0.5, c + B * 0.5, c + B * 0.5], outline=(120, 116, 190, 255), width=SS)
    hx = hex_points(c, c, B * 0.47, 0)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hx, fill=255)
    nut = metal(big, c, c, B * 0.5, base=186, amp=64, lobes=3, rot=-30, spin=False)
    nut.putalpha(ImageChops.multiply(nut.getchannel("A"), m))
    nsh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(nsh).polygon([(x + SS, y + SS * 2) for x, y in hx], fill=(0, 0, 0, 110))
    im = Image.alpha_composite(im, nsh.filter(ImageFilter.GaussianBlur(SS * 1.5)))
    im = Image.alpha_composite(im, nut)
    d = ImageDraw.Draw(im)
    d.polygon(hx, outline=(96, 102, 112, 255))
    for k in range(6):
        im = glaze(im, "line", [hx[k], (c + (hx[k][0] - c) * 0.86, c + (hx[k][1] - c) * 0.86)], (255, 255, 255, 90), SS)
    d = ImageDraw.Draw(im)
    d.ellipse([c - B * 0.36, c - B * 0.36, c + B * 0.36, c + B * 0.36], fill=(74, 78, 88, 255))
    im = Image.alpha_composite(im, metal(big, c, c, B * 0.345, base=176, amp=60, lobes=2, rot=140, spin=False))
    dy = SS * 2 if pressed else 0
    capr = B * (0.31 if not pressed else 0.30)
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    hl = np.clip(1 - np.sqrt((xx - c + capr * 0.35) ** 2 + (yy - c - dy + capr * 0.4) ** 2) / (capr * 1.3), 0, 1)
    sh_ = (178 if not pressed else 156) + 34 * hl
    cap = np.stack([sh_, sh_ * 1.0, sh_ * 1.03], -1)
    a2 = np.clip((capr - np.sqrt((xx - c) ** 2 + (yy - c - dy) ** 2)) * 1.5, 0, 1) * 255
    im = Image.alpha_composite(im, Image.fromarray(np.concatenate([np.clip(cap, 0, 255), a2[..., None]], -1).astype(np.uint8), "RGBA"))
    ImageDraw.Draw(im).ellipse([c - capr, c - capr + dy, c + capr, c + capr + dy], outline=(110, 114, 124, 255), width=SS)
    return downsample(im, size, size)


def led_strip(size, kind, invert=False):
    """A 2-frame strip bound to a switch: frame 1 lit (frame 0 lit when invert). Off is a dark smoked lens with a small
    specular dot, so off and on can't be mistaken for each other; on is a bright dome with a wide halo."""
    big = size * SS
    c = big / 2
    col = {"red": (255, 70, 52), "lilac": (178, 170, 255)}.get(kind, (255, 255, 255))
    frames = []
    for lit in (False, True):
        im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        r = big * 0.19
        if lit:
            gl = Image.new("RGBA", (big, big), (0, 0, 0, 0))
            ImageDraw.Draw(gl).ellipse([c - big * 0.36, c - big * 0.36, c + big * 0.36, c + big * 0.36], fill=rgba(col, 235))
            im = Image.alpha_composite(im, gl.filter(ImageFilter.GaussianBlur(big * 0.07)))
        d = ImageDraw.Draw(im)
        d.ellipse([c - r - SS * 1.4, c - r - SS * 1.4, c + r + SS * 1.4, c + r + SS * 1.4], fill=(26, 32, 40, 255))   # the bezel
        if lit:
            d.ellipse([c - r, c - r, c + r, c + r], fill=rgba(col))
            d.ellipse([c - r * 0.55, c - r * 0.55, c + r * 0.55, c + r * 0.55], fill=(255, 255, 255, 255))
        else:
            dim = tuple(int(v * 0.28 + 20) for v in col)
            d.ellipse([c - r, c - r, c + r, c + r], fill=dim + (255,))
            d.ellipse([c - r * 0.55, c - r * 0.62, c - r * 0.15, c - r * 0.22], fill=(255, 255, 255, 110))     # glint
        frames.append(downsample(im, size, size))
    if invert:
        frames.reverse()
    strip = Image.new("RGBA", (size, size * 2), (0, 0, 0, 0))
    for fi, f in enumerate(frames):
        strip.paste(f, (0, fi * size))
    return strip


def oled_bar_strip():
    """One OLED bar for a step: frame 0 = Rest (a small open circle), frames 1..24 rise: a white rounded-top outline bar."""
    S = 4
    w, h = BAR_W, BAR_H
    strip = Image.new("RGBA", (w, h * BAR_FR), (0, 0, 0, 0))
    for fi in range(BAR_FR):
        im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        bw = 12 * S
        x0 = (w * S - bw) / 2
        if fi == 0:
            r = 4.5 * S
            d.ellipse([w * S / 2 - r, h * S - r * 2 - S, w * S / 2 + r, h * S - S], outline=(255, 255, 255, 255), width=int(1.6 * S))
        else:
            bh = (12 + (fi - 1) * (h - 14) / 23.0) * S
            top = h * S - bh - S
            d.rounded_rectangle([x0, top, x0 + bw, h * S - S], radius=bw / 2.2, outline=(255, 255, 255, 255), width=int(1.7 * S))
        strip.paste(downsample(im, w, h), (0, fi * h))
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
GLY = {   # rectangles on an 11 x 15 grid; polygons for the diagonal
    "T": dict(r=[(0, 0, 11, 3), (4, 0, 7, 15)]),
    # R: the original wordmark sets R apart from A with a notch where the bowl meets the leg (right side, mid-height)
    "R": dict(r=[(0, 0, 11, 3), (0, 0, 3, 15), (8, 0, 11, 8), (0, 6, 9.5, 9), (5.5, 8, 8.5, 11), (8, 10.5, 11, 15)]),
    "A": dict(r=[(0, 0, 11, 3), (0, 0, 3, 15), (8, 0, 11, 15), (0, 7, 11, 10)]),
    "L": dict(r=[(0, 0, 3, 15), (0, 12, 11, 15)]),
    "Z": dict(r=[(0, 0, 11, 3), (0, 12, 11, 15)], p=[[(7.5, 3), (11, 3), (3.5, 12), (0, 12)]]),
}


def wordmark(word, u, col, gap=3):
    """Rounded-square display lettering built from rectangles: drawn at 6x, blurred and thresholded so every corner is round."""
    S = 6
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
    return downsample(im, m.width // S, m.height // S)


def teardrop(d, cx, cy, h, col, S=1):
    r = h * 0.335
    cyc = cy + h / 2 - r
    dist = h - r
    th = math.acos(r / dist)
    pts = [(cx, cy - h / 2), (cx + r * math.sin(th), cyc - r * math.cos(th)), (cx - r * math.sin(th), cyc - r * math.cos(th))]
    d.polygon([(a * S, b * S) for a, b in pts], fill=col)
    d.ellipse([(cx - r) * S, (cyc - r) * S, (cx + r) * S, (cyc + r) * S], fill=col)
    return cyc, r


def drop(im, cx, cy, h, kind, ground, S=4):
    """One raindrop of the face, as a white print: kind 0 teardrop, 1 drop with a groove ring, 2 a tiny 45 with a label hole."""
    pad = int(h) + 6
    big = Image.new("RGBA", (pad * 2 * S, pad * 2 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    c = pad
    white = rgba(WHITE)
    if kind == 2:
        r = h * 0.50
        d.ellipse([(c - r) * S, (c - r) * S, (c + r) * S, (c + r) * S], fill=white)
        d.ellipse([(c - r * 0.20) * S, (c - r * 0.20) * S, (c + r * 0.20) * S, (c + r * 0.20) * S], fill=rgba(ground))
    else:
        cyc, r = teardrop(d, c, c, h, white, S)
        if kind == 1:
            for rr, a in ((0.5, 190),):
                d.ellipse([(c - r * rr) * S, (cyc - r * rr) * S, (c + r * rr) * S, (cyc + r * rr) * S], outline=rgba(ground, a), width=int(S * 0.9))
    sm = downsample(big, pad * 2, pad * 2)
    im.alpha_composite(sm, (int(cx - pad), int(cy - pad)))


def crate_mark(im, cx, cy):
    """Our record crate in the small yellow mark's place: two records standing in a slatted crate, the banana's yellow."""
    S = 6
    big = Image.new("RGBA", (40 * S, 40 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    col, dk = YEL, (150, 110, 18)
    c = 20 * S
    for ox, oy, a in ((-5, 4, 255), (3, 1, 255)):
        d.ellipse([c + (ox - 9) * S, (oy + 3) * S, c + (ox + 9) * S, (oy + 21) * S], fill=(236, 186, 34, a), outline=rgba(dk), width=int(S * 0.8))
        d.ellipse([c + (ox - 2.2) * S, (oy + 10.8) * S, c + (ox + 2.2) * S, (oy + 15.2) * S], fill=(90, 80, 40, 255))
    d.rounded_rectangle([c - 15 * S, 20 * S, c + 15 * S, 35 * S], radius=2 * S, fill=rgba(col), outline=rgba(dk), width=int(S * 0.9))
    for yy in (25, 30):
        d.line([(c - 15 * S, yy * S), (c + 15 * S, yy * S)], fill=rgba(dk), width=int(S * 0.8))
    im.alpha_composite(downsample(big, 40, 40), (int(cx - 20), int(cy - 20)))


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


def cloud_mask(S=3):
    cw, chh = FACE_W + 40, 330
    ox, oy = FACE_X - 20, int(F(0, 140)[1])
    m = Image.new("L", (cw * S, chh * S), 0)
    d = ImageDraw.Draw(m)

    def P(px, py):
        x, y = F(px, py)
        return ((x - ox) * S, (y - oy) * S)

    (x0, y0), (x1, y1) = P(53, 154), P(452, 284)
    d.rounded_rectangle([x0, y0, x1, y1], radius=30 * K * S, fill=255)
    lx, _ = P(126, 0)
    rx, _ = P(380, 0)
    d.rectangle([lx, P(0, 270)[1], rx, P(0, 296)[1]], fill=255)
    for k, (px, py) in enumerate([(139, 295), (176, 304), (214, 306), (252, 307), (290, 306), (328, 304), (366, 295)]):
        cx, cy = P(px, py)
        r = 23 * K * S
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return downsample(m, cw, chh), ox, oy


def cloud(im):
    m, ox, oy = cloud_mask()
    cw, chh = m.size
    sh = Image.new("RGBA", (cw, chh), (0, 0, 0, 0))
    sh.putalpha(m.point(lambda v: int(v * 0.30)))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)), (ox + 1, oy + 5))
    glow = Image.new("RGBA", (cw, chh), (210, 214, 255, 0))
    glow.putalpha(m.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(5)).point(lambda v: int(v * 0.35)))
    im.alpha_composite(glow, (ox, oy))
    body = linear(cw, chh, CLOUD_HI, CLOUD_LO, 100).convert("RGBA")
    body.putalpha(m)
    im.alpha_composite(body, (ox, oy))
    edge = ImageChops.subtract(m, m.filter(ImageFilter.MinFilter(5)))
    rim = Image.new("RGBA", (cw, chh), (255, 255, 255, 0))
    rim.putalpha(edge.point(lambda v: int(v * 0.8)))
    im.alpha_composite(rim.filter(ImageFilter.GaussianBlur(0.8)), (ox, oy))
    lo = Image.new("RGBA", (cw, chh), (170, 170, 214, 0))
    lo.putalpha(ImageChops.subtract(m.filter(ImageFilter.MaxFilter(3)), m).point(lambda v: int(v * 0.5)))
    im.alpha_composite(lo, (ox, oy))


def jack_barrel(im, cx, y_top, y_bot, w=58):
    S = 4
    big = Image.new("RGBA", (w * S, (y_bot - y_top) * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * S - 1, big.height - 1], radius=10 * S, fill=(34, 38, 44, 255))
    d.rounded_rectangle([5 * S, 3 * S, w * S / 2 - 3 * S, 12 * S], radius=4 * S, fill=(58, 64, 72, 255))
    d.rounded_rectangle([w * S / 2 + 3 * S, 3 * S, w * S - 5 * S, 12 * S], radius=4 * S, fill=(58, 64, 72, 255))
    nut = downsample(big, w, y_bot - y_top)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([cx - w // 2 + 2, y_top + 3, cx + w // 2 + 2, y_bot + 3], radius=8, fill=(0, 0, 0, 110))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(3)))
    im.alpha_composite(nut, (int(cx - w // 2), int(y_top)))


def oled_window(im):
    (ax, ay), (bx, by) = F(OLED_OUT[0], OLED_OUT[1]), F(OLED_OUT[2], OLED_OUT[3])
    soft_shadow(im, [ax + 1, ay + 4, bx + 3, by + 6], 90, 4, "rr", 40)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([ax - 2, ay - 2, bx + 2, by + 2], radius=58, fill=(34, 46, 58, 255))
    d.rounded_rectangle([ax, ay, bx, by], radius=56, fill=(6, 6, 8, 255))
    (cx0, cy0), (cx1, cy1) = F(OLED_IN[0], OLED_IN[1]), F(OLED_IN[2], OLED_IN[3])
    d.rectangle([cx0, cy0, cx1, cy1], fill=(0, 0, 0, 255))
    gl = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(gl).polygon([(ax + 10, ay + 8), (ax + (bx - ax) * 0.55, ay + 8), (ax + 10, ay + (by - ay) * 0.5)], fill=(255, 255, 255, 10))
    im.alpha_composite(gl)


def oled_bar_boxes():
    (cx0, cy0), (cx1, cy1) = F(OLED_IN[0], OLED_IN[1]), F(OLED_IN[2], OLED_IN[3])
    pitch = (cx1 - cx0 - 8) / 8.0
    return [(int(cx0 + 5 + k * pitch + (pitch - BAR_W) / 2), int(cy1 - BAR_H - 6)) for k in range(8)]


def draw_face(im):
    x0, y0, w, h = FACE_X, FACE_Y, FACE_W, FACE_H
    for px in (130, 310, 423):
        jack_barrel(im, F(px, 0)[0], y0 - 26, y0 + 8)
    gaps = [("top", F(127, 0)[0] - 14, F(127, 0)[0] + 14), ("top", F(231, 0)[0] - 16, F(231, 0)[0] + 16),
            ("top", F(310, 0)[0] - 16, F(310, 0)[0] + 16), ("top", F(425, 0)[0] - 14, F(425, 0)[0] + 14),
            ("bottom", F(200, 0)[0], F(301, 0)[0])]
    enclosure(im, x0, y0, w, h, radius=32, seed=7, gaps=gaps)
    d = ImageDraw.Draw(im, "RGBA")
    ty = y0 + 14
    ax = F(127, 0)[0]
    d.polygon([(ax - 6, ty + 4), (ax + 6, ty + 4), (ax, ty - 6)], fill=rgba(WHITE))            # the jack arrows
    ax = F(425, 0)[0]
    d.polygon([(ax - 6, ty - 4), (ax + 6, ty - 4), (ax, ty + 6)], fill=rgba(WHITE))
    mx = F(231, 0)[0]
    d.ellipse([mx - 9, ty - 9, mx + 9, ty + 9], outline=rgba(WHITE), width=2)                   # the MIDI din
    for k in range(5):
        a = math.radians(180 + 45 * k)
        d.ellipse([mx + 5.5 * math.cos(a) - 1.4, ty + 4 + 5.5 * math.sin(a) - 1.4, mx + 5.5 * math.cos(a) + 1.4, ty + 4 + 5.5 * math.sin(a) + 1.4], fill=rgba(WHITE))
    ex = F(310, 0)[0]
    d.line([(ex - 9, ty - 3), (ex + 9, ty + 3)], fill=rgba(WHITE), width=3)
    d.line([(ex - 9, ty + 4), (ex + 9, ty - 2)], fill=rgba(WHITE), width=3)
    crate_mark(im, *F(40, 52))
    oled_window(im)
    lab = font(FONT_SEMI, 15)
    for name, (px, py) in TACTS.items():
        bx, by = F(px, py)
        im.alpha_composite(tact_sprite(TACT_SZ), (int(bx - TACT_SZ / 2), int(by - TACT_SZ / 2)))
    d = ImageDraw.Draw(im, "RGBA")
    for txt, (px, py) in (("CLOCK", (308, 73)), ("RANDOM", (367, 100)), ("ENVELOPE", (424, 73))):
        tracked(d, F(px, py), txt, lab, rgba(WHITE), track=0.8)
    tracked(d, F(250, 94), "PATCH / BANK", lab, rgba(WHITE), track=0.8)
    tracked(d, F(250, 105), "SAVE", lab, rgba(WHITE), track=0.8)
    cloud(im)
    d = ImageDraw.Draw(im, "RGBA")
    for (px, py), cap in zip(KNOB_PHOTO, KNOB_CAPS):
        tracked(d, (F(px, 0)[0], F(0, 233.5)[1]), cap, font(FONT_MED, 15), rgba(INK), track=-0.2)
    for (px, py) in KEY_PHOTO:            # the touch keys sit in recesses
        kx, ky = F(px, py)
        d.ellipse([kx - 18, ky - 17, kx + 18, ky + 19], fill=(224, 224, 242, 120))
    wm = wordmark("TRALALAZ", 1.32, INK)
    cx, cy = F(258, 293)
    hi = wordmark("TRALALAZ", 1.32, (255, 255, 255))
    hi.putalpha(hi.getchannel("A").point(lambda v: v // 2))
    im.alpha_composite(hi, (int(cx - wm.width / 2 + 1), int(cy - wm.height / 2 + 1)))
    im.alpha_composite(wm, (int(cx - wm.width / 2), int(cy - wm.height / 2)))
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, F(63, 363), "SEQUENCE FX", lab, rgba(WHITE), track=0.2)
    tracked(d, F(438, 358), "TAP", lab, rgba(WHITE), track=0.8)
    tracked(d, F(438, 370), "PATCH / BANK", lab, rgba(WHITE), track=0.2)
    tracked(d, F(251, 416), "GREASYCRATEZ", lab, rgba(WHITE), track=1.4)
    # it's raining records: teardrop high, a drop with a groove ring lower, a tiny 45 at the bottom
    for px, py, hh in ((114, 322, 17), (400, 322, 15), (177, 351, 17), (369, 352, 27),
                       (307, 381, 15), (123, 392, 24), (200, 396, 18), (338, 399, 16)):
        kind = 0 if py < 335 else (1 if py < 372 else 2)
        bx, by = F(px, py)
        drop(im, bx, by, hh * K, kind, mix(SLATE_HI, SLATE_LO, 0.7))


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


def draw_pedal_tab():
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    draw_face(im)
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
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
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
    for p, (px, py) in zip(KNOB_PARAMS, KNOB_PHOTO):
        cx, cy = F(px, py)
        wg.append(dict(kind="bigknob", param=p, x=int(cx - KNOB_SZ / 2), y=int(cy - KNOB_SZ / 2), w=KNOB_SZ, h=KNOB_SZ))
    for k, (px, py) in enumerate(KEY_PHOTO):
        cx, cy = F(px, py)
        wg.append(dict(kind="key", param="Key %d" % (k + 1), x=int(cx - KEY_SZ / 2), y=int(cy - KEY_SZ / 2), w=KEY_SZ, h=KEY_SZ))
    cx, cy = F(*TACTS["Clock"])
    wg.append(dict(kind="clocktact", param="Clock", x=int(cx - 40), y=int(cy - TACT_SZ / 2), w=80, h=TACT_SZ + 28))
    cx, cy = F(*TACTS["Random"])
    wg.append(dict(kind="tact", param="Random", x=int(cx - TACT_SZ / 2), y=int(cy - TACT_SZ / 2), w=TACT_SZ, h=TACT_SZ))
    cx, cy = F(*TACTS["Envelope"])
    wg.append(dict(kind="envtact", param="Envelope", x=int(cx - 42), y=int(cy - 24), w=84, h=76))
    for p, (px, py) in STOMPS.items():
        cx, cy = F(px, py)
        wg.append(dict(kind="stomp", param=p, x=int(cx - STOMP_SZ / 2), y=int(cy - STOMP_SZ / 2), w=STOMP_SZ, h=STOMP_SZ))
    for nm, (px, py, sz, kind, p, inv) in LEDS.items():
        cx, cy = F(px, py)
        wg.append(dict(kind="led", param=p, x=int(cx - sz / 2), y=int(cy - sz / 2), w=sz, h=sz, ledkind=kind,
                       key=led_key(nm, kind)))
    return wg


def led_key(name, kind):
    return "led_%s_%s.png" % (kind, name.replace(" ", "").lower())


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
    kids = [focus_child(KNOB_SZ, KNOB_SZ),
            entry("knob", "Knob", knob_filmstrip_data("big_knob.png", 64), "0 0 %d %d" % (KNOB_SZ, KNOB_SZ), "No", "Show", "Always"),
            vlabel((236, 240, 246), 16, 13, 35, 66, 22)]
    defs["bigknob"] = component_definition(acts("knob overlay"), kids, "00000000")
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
    kids = [entry("tact", "Button", button_data("tact_off.png", "tact_off.png", 1, 1), "20 0 %d %d" % (TACT_SZ, TACT_SZ), "No", "Show", "Always"),
            vlabel(WHITE, 16, 0, TACT_SZ + 2, 80, 22)]
    defs["clocktact"] = component_definition([], kids, "00000000")
    kids = [focus_child(84, 76),
            entry("knob", "Knob", knob_filmstrip_data("env_tact.png", 4), "%d 0 %d %d" % ((84 - TACT_SZ - 8) // 2, TACT_SZ + 8, TACT_SZ + 8), "No", "Show", "Always"),
            vlabel(WHITE, 16, 0, TACT_SZ + 12, 84, 22)]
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


CELL_OF = {"bigknob": "bigknob", "pknob": "pknob", "ptog": "ptog", "pseg": "pseg", "clocktact": "clocktact", "envtact": "envtact",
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
            if k in CELL_OF:
                ch.append(entry(nm, CELL_OF[k], obj(("version", 1), ("handleName", "Data")), bounds, "Yes", "Hide", "Always", remap=remap))
            elif k == "ring":
                ch.append(entry(nm, "ring_%s" % UCOLS[wd["ci"]][0].lower(), obj(("version", 1), ("handleName", "Data")), bounds, "Yes", "Hide", "Always", remap=remap))
            elif k == "key":
                ch.append(entry(nm, "Button", button_data("key_on.png", "key_off.png", 1, 1), bounds, "No", "Hide", "Always", remap=remap))
            elif k == "tact":
                ch.append(entry(nm, "Button", button_data("tact_on.png", "tact_off.png", 1, 1), bounds, "No", "Hide", "Always", remap=remap))
            elif k == "stomp":
                ch.append(entry(nm, "Button", button_data("stomp_on.png", "stomp_off.png", 1, 1), bounds, "No", "Hide", "Always", remap=remap))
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
            im.alpha_composite(frame(assets["big_knob.png"], fi(64), 64), (x, y))
            tracked(d, (x + w / 2, y + 46), txt, font(FONT_SEMI, 16), (236, 240, 246, 255), track=0.2)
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
            im.alpha_composite(assets["tact_off.png"], (x + 20, y))
            tracked(d, (x + w / 2, y + TACT_SZ + 13), txt, font(FONT_SEMI, 16), rgba(WHITE), track=0.2)
        elif k == "tact":
            im.alpha_composite(assets["tact_on.png" if nv >= 0.5 else "tact_off.png"], (x, y))
        elif k == "envtact":
            im.alpha_composite(frame(assets["env_tact.png"], fi(4), 4), (x + (w - TACT_SZ - 8) // 2, y))
            tracked(d, (x + w / 2, y + TACT_SZ + 23), txt, font(FONT_SEMI, 16), rgba(WHITE), track=0.2)
        elif k == "key":
            im.alpha_composite(assets["key_on.png" if nv >= 0.5 else "key_off.png"], (x, y))
        elif k == "stomp":
            im.alpha_composite(assets["stomp_on.png" if nv >= 0.5 else "stomp_off.png"], (x, y))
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

    save("big_knob.png", black_knob_strip(KNOB_SZ))
    save("panel_knob.png", black_knob_strip(PKNOB))
    save("stomp_off.png", stomp())
    save("stomp_on.png", stomp(pressed=True))
    save("tact_off.png", tact_sprite(TACT_SZ))
    save("tact_on.png", tact_sprite(TACT_SZ, lit=True))
    env = Image.new("RGBA", (TACT_SZ + 8, (TACT_SZ + 8) * 4), (0, 0, 0, 0))
    for k in range(4):
        env.paste(tact_sprite(TACT_SZ + 8, lit=False, pips=(4, k)), (0, k * (TACT_SZ + 8)))
    save("env_tact.png", env)
    save("key_off.png", key_sprite(KEY_SZ, False))
    save("key_on.png", key_sprite(KEY_SZ, True))
    for nm, (px, py, sz, kind, p, inv) in LEDS.items():
        save(led_key(nm, kind), led_strip(sz, kind, inv))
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
