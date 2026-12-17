"""Tralalaz face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No dependencies.

Face units: 485 wide x 407 tall, origin top left = the reference photo's pixels (briefs/Tralalaz-ref, never shipped)
minus the box's corner (8, 21). A face unit is one photo pixel. The box is the landscape die-cast pedal, 145 x 121 mm.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 485, 407
PED_W = 5.71                         # inches across
PED_L = PED_W * FH / FW              # 4.79 deep
PED_H = 1.55                         # box height
UNIT = PED_W / FW                    # inches per face unit
OX, OY = 8, 21                       # photo px -> face units


def P(px, py):
    """Photo pixels -> face units."""
    return (px - OX, py - OY)


KNOB_PARAMS = ("Volume", "Mode", "BPM", "Rotate")
KNOBS = {p: P(x, 193) for p, x in zip(KNOB_PARAMS, (123, 208, 294, 380))}
KNOB_R = 27
KEYS = {"Key %d" % (k + 1): P(132 + 34.65 * k, 260) for k in range(8)}
KEY_R = 12.5
TACTS = {"Patch": P(250, 127), "Clock": P(308, 99), "Random": P(367, 127), "Envelope": P(424, 98)}
TACT_R = 11.5
STOMPS = {"Seq FX On": P(55, 319), "Active": P(251, 383), "Tap": P(447, 319)}
# lamps: name -> (u, v, radius)
LEDS = {"Seq FX On": P(55, 389) + (5.2,), "Active": P(250, 340) + (5.2,), "Tap": P(447, 388) + (5.2,),
        "Clock": P(330, 88) + (4.0,), "Random": P(389, 116) + (4.0,)}
OLED_OUT = (50 - OX, 51 - OY, 198 - OX, 146 - OY)       # u0, v0, u1, v1
OLED_IN = (77 - OX, 70 - OY, 174 - OX, 127 - OY)
JACKS_U = (127 - OX, 310 - OX, 423 - OX)               # on the back wall, face units from the left


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
