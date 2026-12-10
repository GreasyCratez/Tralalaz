"""bent_spec.py - Tralalaz's BENT page: the pitch-shift sequencer's board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Tralalaz's board).

The board is a small arpeggiator pedal: a DSP does the pitch shifts (a window of audio is grabbed and replayed at a new
speed), a bucket of SRAM holds that window for Hold / Glitch, a codec turns the guitar into numbers and back, a
capacitive touch controller reads the eight keys, an OLED driver lights the pixel bars, and a tempo crystal times the
steps. The bends:
  GRAIN      the shifter's window cap swapped for another      -> the grains warble and buzz
  SLEW       the step clock's glide cap leaks                  -> steps swoop into each other and overshoot
  JITTER     a dirty timing cap on the step clock              -> steps stall, fire twice, fire late
  SMEAR      the codec's output soldered back to the shifter   -> the wet signal re-enters: climbing spirals
  DRIFT      a trimpot across the tempo crystal                -> the shifter's clock drifts, steps land off pitch
  CRUSH      the DSP's data bus cut with a knife               -> the low bits are lost
  TOUCH CAL  jumper blocks on the touch controller: Stock, Ghost (phantom touches), Stuck (a key will not let go)
  BEND       the toggle that switches all of it in (down = the stock pedal)
Storm solder mask (a deep version of the pedal's slate blue-grey), a wind-up music box in the copper, REV GC-67.

Q-Links in COLUMNS (the house direction): left column (bank 1) Grain, Slew, Jitter, Smear; right column (bank 2) Drift,
Crush, Touch Cal, BEND. The two-column layout, the storm mask and the music box are registered here at import, so
bent_board.py stays identical to the master.
"""

import math

from PIL import Image, ImageDraw

import bent_board as bb

# ---- storm mask: the pedal's slate blue-grey, gone deep ----------------------------------------------------------
bb.MASKS.setdefault("storm", dict(sub=(12, 20, 30), pour=(40, 58, 74), hi=(52, 74, 94), hi2=(92, 118, 140),
                                  hatch=(84, 110, 134), panel=(8, 13, 20), line=(208, 220, 230), dim=(170, 188, 204),
                                  edge=(6, 12, 20), bevel=(60, 88, 112)))

_mascot_mask = bb.mascot_mask


def _musicbox_mask(kind, x, y, s=1.0):
    """A wind-up music box: a box with its lid open, a crank on the side, a pinned cylinder, notes floating up."""
    if kind != "musicbox":
        return _mascot_mask(kind, x, y, s)
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def rrect(x0, y0, x1, y1, r, fill=255):
        (ax, ay), (bx, by) = T(x0, y0), T(x1, y1)
        d.rounded_rectangle([bb.P(ax), bb.P(ay), bb.P(bx), bb.P(by)], radius=bb.P(r * s), fill=fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    rrect(30, 86, 190, 156, 9)                                    # the box
    rrect(42, 98, 178, 120, 5, 0)                                 # the cylinder's window
    for k in range(9):                                            # the cylinder's pins
        ell(52 + k * 14.5, 109, 2.6, 2.6)
    rrect(42, 128, 178, 146, 4, 0)                                # a front panel moat
    ell(110, 137, 5, 5)                                           # a keyhole
    poly([(30, 82), (190, 82), (178, 30), (22, 22)])              # the lid, tipped open
    poly([(42, 74), (176, 74), (167, 40), (34, 33)], 0)
    for k in range(5):                                            # the comb teeth on the lid's inside
        rrect(48 + k * 24, 46 - k * 1.3, 52 + k * 24, 70, 1.5)
    for sx in (44, 176):                                          # feet
        ell(sx, 160, 10, 5)
    pth = [(190, 124), (206, 124), (216, 112), (216, 92)]         # the crank
    for (ax, ay), (bx, by) in zip(pth, pth[1:]):
        for t in range(0, 11):
            ell(ax + (bx - ax) * t / 10, ay + (by - ay) * t / 10, 5, 5)
    ell(216, 86, 11, 11)
    ell(216, 86, 5, 5, 0)
    for nx, ny in ((96, 8), (136, -6), (66, -16)):                # notes drifting up from the lid
        ell(nx, ny + 12, 8, 6)
        rrect(nx + 5, ny - 14, nx + 8, ny + 12, 1.2)
    rrect(96 + 5, 8 - 14, 136 + 8, 8 - 10, 1.2)                   # a beam joining two notes
    rim = [T(30, 82), T(190, 82), T(178, 30), T(22, 22), T(30, 82)]
    extras.append((rim, 2.6))
    dots += [T(110, 137) + (3.0 * s,)]
    return m, extras, dots


bb.mascot_mask = _musicbox_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)
ROW_Y = (44, 186, 328, 470)


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
DSP = (660, 300)         # the pitch-shifting DSP, a 100-pin flat pack
RAM = (520, 110)         # the bucket of SRAM (Hold / Glitch)
OLEDDRV = (870, 160)     # the OLED driver
CODEC = (520, 536)       # the audio codec
TOUCH = (730, 470)       # the capacitive touch controller
XTAL = (760, 224)        # the tempo crystal
RT = (810, 274)          # DRIFT: the trimpot across the crystal
FPC = (850, 70)          # the OLED's flat cable
PADS = [(610 + 38 * k, 548) for k in range(8)]       # the eight touch pads
CAPS = {"grain": (420, 214), "slew": (430, 336), "jitter": (410, 500)}


def qfp(d, cx, cy, size, lines):
    n = 14
    half = size / 2
    for k in range(n):
        t = -half + size * (k + 0.5) / n
        for sgn in (-1, 1):
            d.rectangle([bb.P(cx + t - 1.3), bb.P(cy + sgn * half - (0 if sgn > 0 else 9)),
                         bb.P(cx + t + 1.3), bb.P(cy + sgn * half + (9 if sgn > 0 else 0))], fill=(196, 196, 192))
            d.rectangle([bb.P(cx + sgn * half - (0 if sgn > 0 else 9)), bb.P(cy + t - 1.3),
                         bb.P(cx + sgn * half + (9 if sgn > 0 else 0)), bb.P(cy + t + 1.3)], fill=(196, 196, 192))
    d.rectangle([bb.P(cx - half), bb.P(cy - half), bb.P(cx + half), bb.P(cy + half)], fill=(26, 26, 28),
                outline=(64, 64, 68), width=bb.PW(1))
    d.ellipse([bb.P(cx - half + 7), bb.P(cy - half + 7), bb.P(cx - half + 15), bb.P(cy - half + 15)], fill=(70, 70, 74))
    f = bb.sys_font("consolab.ttf", 16)
    for k, t in enumerate(lines):
        d.text((bb.P(cx + 4), bb.P(cy - 12 + k * 24)), t, font=f, fill=(206, 206, 200), anchor="mm")
    bb.silk_rect(d, (cx - half - 16, cy - half - 16, cx + half + 16, cy + half + 16), r=4)


def fpc(d, cx, cy, w):
    d.rectangle([bb.P(cx - w / 2), bb.P(cy - 9), bb.P(cx + w / 2), bb.P(cy + 9)], fill=(236, 234, 226),
                outline=(120, 118, 112), width=bb.PW(1))
    n = int(w / 6)
    for k in range(n):
        px = cx - w / 2 + 6 + k * (w - 12) / (n - 1)
        d.rectangle([bb.P(px - 1.2), bb.P(cy - 18), bb.P(px + 1.2), bb.P(cy - 9)], fill=(214, 172, 80))
    d.rectangle([bb.P(cx - w / 2 + 3), bb.P(cy - 1), bb.P(cx + w / 2 - 3), bb.P(cy + 6)], fill=(150, 96, 52))
    bb.silk_text(d, (cx - w / 2, cy + 14), "J1 OLED", 14)


def touch_pad(d, cx, cy, k):
    """A round copper touch pad with its numbered silk ring (the touch key's other half)."""
    d.ellipse([bb.P(cx - 13), bb.P(cy - 13), bb.P(cx + 13), bb.P(cy + 13)], fill=(214, 172, 80), outline=(150, 112, 44),
              width=bb.PW(1))
    d.ellipse([bb.P(cx - 5), bb.P(cy - 5), bb.P(cx + 5), bb.P(cy + 5)], fill=(150, 112, 44))
    bb.silk_text(d, (cx - 4, cy + 16), str(k + 1), 13)


def parts(d, lyr):
    _ = lyr
    qfp(d, DSP[0], DSP[1], 112, ["PITCH", "DSP"])
    bb.silk_text(d, (DSP[0] - 56, DSP[1] - 88), "U1", 14)
    bb.dip(d, RAM[0], RAM[1], 16, 150, 44, ["SRAM", "HOLD"], print_size=14)
    bb.silk_text(d, (RAM[0] - 86, RAM[1] - 14), "U2", 14)
    bb.dip(d, OLEDDRV[0], OLEDDRV[1], 8, 96, 40, ["OLED", "DRV"], print_size=13)
    bb.silk_text(d, (OLEDDRV[0] + 58, OLEDDRV[1] - 14), "U3", 14)
    bb.dip(d, CODEC[0], CODEC[1], 8, 104, 40, ["CODEC", "24-BIT"], print_size=13)
    bb.silk_text(d, (CODEC[0] - 76, CODEC[1] - 14), "U4", 14)
    bb.dip(d, TOUCH[0], TOUCH[1], 8, 104, 40, ["CAP", "TOUCH"], print_size=13)
    bb.silk_text(d, (TOUCH[0] + 58, TOUCH[1] - 14), "U5", 14)
    bb.crystal(d, XTAL[0], XTAL[1], "12.288")
    bb.silk_text(d, (XTAL[0] - 14, XTAL[1] - 34), "Y1", 13)
    bb.trimpot(d, RT[0], RT[1], 24, 30)
    bb.silk_text(d, (RT[0] - 14, RT[1] + 20), "RV1", 12)
    fpc(d, FPC[0], FPC[1], 150)
    for k, (px, py) in enumerate(PADS):
        touch_pad(d, px, py, k)
    bb.resistor(d, 380, 424, 400)
    bb.silk_text(d, (390, 382), "R7", 13)
    bb.ceramic(d, 590, 176, 9, "104")
    bb.ceramic(d, 612, 176, 9, "104")


def on_tape(d, lyr):
    _ = lyr
    bb.film_box(d, CAPS["grain"][0], CAPS["grain"][1], 50, 26, "22n", (196, 120, 40))      # GRAIN: the window cap
    bb.leads(d, (CAPS["grain"][0] - 12, CAPS["grain"][1] + 12), (CAPS["grain"][0] - 16, CAPS["grain"][1] + 26), 2)
    bb.leads(d, (CAPS["grain"][0] + 12, CAPS["grain"][1] + 12), (CAPS["grain"][0] + 16, CAPS["grain"][1] + 26), 2)
    bb.film_box(d, CAPS["slew"][0], CAPS["slew"][1], 50, 26, "1u", (40, 60, 150))          # SLEW: the glide cap
    bb.leads(d, (CAPS["slew"][0] - 12, CAPS["slew"][1] + 12), (CAPS["slew"][0] - 16, CAPS["slew"][1] + 26), 2)
    bb.leads(d, (CAPS["slew"][0] + 12, CAPS["slew"][1] + 12), (CAPS["slew"][0] + 16, CAPS["slew"][1] + 26), 2)
    bb.electrolytic(d, CAPS["jitter"][0], CAPS["jitter"][1], 16, "47u")                    # JITTER: the dirty timing cap
    # TOUCH CAL: three jumper blocks beside the touch controller (Stock, Ghost, Stuck)
    for k, lab in enumerate(("STK", "GST", "STU")):
        bx = TOUCH[0] - 60 + k * 50
        d.rectangle([bb.P(bx - 18), bb.P(TOUCH[1] - 70), bb.P(bx + 18), bb.P(TOUCH[1] - 52)], fill=(30, 30, 34),
                    outline=(80, 80, 86), width=bb.PW(1))
        bb.silk_text(d, (bx - 14, TOUCH[1] - 48), lab, 12)


PRODUCT = "Tralalaz"
TABS = ["PEDAL", "SEQ", "USER", "BENT"]
ACTIVE = 3
DEMO = {"Grain": (0.3, "30"), "Slew": (0.0, "0"), "Jitter": (0.15, "15"), "Smear": (0.4, "40"),
        "Drift": (0.55, "55"), "Crush": (0.0, "0"), "Touch Cal": (1, "Ghost"), "Bend": (1, "")}

SPEC = dict(
    mask="storm",
    title="TRALALAZ",
    rev="REV GC-67",
    mascot=("musicbox", 590, 50, 1.3),
    seed=67,
    top=[
        dict(kind="knob", param="Grain", name="Grain", pad_dx=LPAD, to=(CAPS["grain"][0] - 20, CAPS["grain"][1] + 20),
             path=bb.route_hv(lpad(0), (CAPS["grain"][0] - 16, CAPS["grain"][1] + 26))),
        dict(kind="knob", param="Slew", name="Slew", pad_dx=LPAD, to=(CAPS["slew"][0] - 20, CAPS["slew"][1] + 20),
             path=bb.route_hv(lpad(1), (CAPS["slew"][0] - 16, CAPS["slew"][1] + 26))),
        dict(kind="knob", param="Jitter", name="Jitter", pad_dx=LPAD, to=(CAPS["jitter"][0], CAPS["jitter"][1] + 16),
             path=bb.route_hv(lpad(2), (CAPS["jitter"][0] - 10, CAPS["jitter"][1] + 14))),
        dict(kind="knob", param="Smear", name="Smear", pad_dx=LPAD, to=(CODEC[0] - 56, CODEC[1] + 8),
             path=bb.route_hv(lpad(3), (CODEC[0] - 60, CODEC[1] + 12))),
    ],
    bottom=[
        dict(kind="knob", param="Drift", name="Drift", pad_dx=RPAD, to=(RT[0] + 14, RT[1] + 6),
             path=bb.route_hv(rpad(0), (RT[0] + 16, RT[1] + 4))),
        dict(kind="knob", param="Crush", name="Crush", pad_dx=RPAD, to=(DSP[0] + 56, DSP[1] - 20),
             path=bb.route_hv(rpad(1), (DSP[0] + 66, DSP[1] - 24))),
        dict(kind="seg", param="Touch Cal", name="Touch Cal", options=["Stock", "Ghost", "Stuck"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(DSP[0] - 56, DSP[1] - 30), (DSP[0] - 130, DSP[1] - 30), (RAM[0] + 76, RAM[1] + 10)],         # DSP -> SRAM
        [(DSP[0] + 56, DSP[1] - 40), (OLEDDRV[0] - 52, OLEDDRV[1] + 8)],                                 # DSP -> OLED driver
        [(OLEDDRV[0], OLEDDRV[1] - 20), (FPC[0], FPC[1] + 22)],                                          # driver -> cable
        [(DSP[0] - 20, DSP[1] + 56), (DSP[0] - 20, 440), (CODEC[0] + 52, 440), (CODEC[0] + 52, CODEC[1] - 20)],   # DSP <-> codec
        [(XTAL[0] - 30, XTAL[1] + 4), (DSP[0] + 56, DSP[1] - 60)],                                       # crystal -> DSP
        [(DSP[0] + 30, DSP[1] + 56), (TOUCH[0] - 52, TOUCH[1] - 6)],                                     # DSP -> touch controller
        [(TOUCH[0], TOUCH[1] + 20), (TOUCH[0], 520), (PADS[0][0], 520), (PADS[7][0], 520)],              # touch -> pads
    ],
    parts=parts,
    tape=[(CAPS["grain"][0], CAPS["grain"][1] + 6, 70, 40, 2.0, 41), (CAPS["slew"][0], CAPS["slew"][1] + 6, 70, 40, -3.0, 42),
          (TOUCH[0] - 10, TOUCH[1] - 62, 160, 34, 1.0, 43)],
    on_tape=on_tape,
    wires=[
        ((CODEC[0] + 50, CODEC[1] - 24), (610, 470), (560, 380), (DSP[0] - 56, DSP[1] + 30), (60, 200, 220)),  # SMEAR: out -> in
        ((DSP[0] + 44, DSP[1] - 16), (780, 330), (800, 360), (RT[0] + 30, RT[1] + 12), (240, 200, 40)),          # DRIFT: crystal side
    ],
    leads=[],
    glue=[(RT[0], RT[1] + 2, 30, 24)],
    kapton=[(DSP[0] + 72, DSP[1] - 24, 40, 12, 80, 44)],
    notes=[
        (440, 170, "window cap: buzz", 19, -2),
        (440, 300, "glide cap leaks", 19, 3),
        (440, 462, "dirty timing cap", 19, -3),
        (330, 538, "wet back in", 19, 3),
        (770, 348, "clock drifts", 19, -2),
        (800, 396, "bus cut: lost bits", 19, 3),
        (640, 400, "ghost / stuck", 19, -3, bb.PAINT_RED),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 604), (924, 600), (948, 588)]],
    skulls=[(1150, 120, 10)],
    stars=[(350, 140), (944, 380)],
    tag=(880, 410),
    legend=(350, 584),
)
