"""Optional art bake: blender -b -P tools/render_pedal.py [-- --draft] (Blender 5.x), after python tools/face_paint.py.

The normal MPC build uses this script's checked-in results in tools/chassis/: pedal.png (the colour plate, 1280 x 628:
the pedal on a warm wooden table), table.png (the same table, empty, the background of the other pages) and anchors.json
(where every live control sits on the screen). All geometry, materials and lighting are original. Positions are in
inches (face_geom.py). Same route as Junkz / Howlz / Chirpz 0.2.0 (handbook references/pedal-3d-process.md), with a
procedural wooden table instead of a dim studio floor.
"""
import json
import math
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))
import face_geom as G  # noqa: E402

DRAFT = "--draft" in sys.argv
OUT = TOOLS / "chassis"
OUT.mkdir(exist_ok=True)
SW, SH = 1280, 628
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 28 if DRAFT else 260
scene.cycles.use_denoising = True
prefs = bpy.context.preferences.addons["cycles"].preferences
for backend in ("OPTIX", "CUDA", "HIP", "METAL"):
    try:
        prefs.compute_device_type = backend
        prefs.refresh_devices()
        if any(dev.type == backend for dev in prefs.devices):
            for dev in prefs.devices:
                dev.use = dev.type == backend
            scene.cycles.device = "GPU"
            break
    except (TypeError, RuntimeError):
        continue
scene.render.resolution_x, scene.render.resolution_y = SW, SH
scene.render.resolution_percentage = 100
scene.render.image_settings.color_mode = "RGB"
scene.world = bpy.data.worlds.new("Warm room")
scene.world.use_nodes = True
scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.30, 0.24, 0.19, 1)
scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"


def material(name, color, metal=0.0, rough=0.4, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes["Principled BSDF"]
    p.inputs["Base Color"].default_value = (*color, 1)
    p.inputs["Metallic"].default_value = metal
    p.inputs["Roughness"].default_value = rough
    if coat:
        p.inputs["Coat Weight"].default_value = coat
        p.inputs["Coat Roughness"].default_value = 0.06
    return m


def srgb(c):
    return tuple(((v / 255.0) / 12.92) if v / 255.0 <= 0.04045 else (((v / 255.0) + 0.055) / 1.055) ** 2.4 for v in c)


SLATE = srgb((72, 92, 108))        # the enamel: the print's ground, exactly
chrome = material("Chrome", (0.86, 0.85, 0.82), 1.0, 0.09)
nickel = material("Satin nickel", (0.62, 0.61, 0.58), 1.0, 0.30)
lilac_metal = material("Periwinkle ring", srgb((150, 146, 214)), 1.0, 0.26)
black = material("Black anodised", (0.012, 0.012, 0.014), 0.0, 0.24, 0.55)
key_black = material("Black key", (0.020, 0.021, 0.024), 0.0, 0.34, 0.35)
rubber = material("Black plastic", (0.012, 0.012, 0.012), 0.0, 0.5)
lens = material("Lamp lens", (0.02, 0.02, 0.022), 0.0, 0.08, 0.9)

# the enamel: the painted face on the top, plain slate everywhere else, one clear coat over both
enamel = material("Slate enamel", SLATE, 0.0, 0.42, 0.25)
nt = enamel.node_tree
bsdf = nt.nodes["Principled BSDF"]
bsdf.inputs["Coat Roughness"].default_value = 0.22
tc = nt.nodes.new("ShaderNodeTexCoord")
mp = nt.nodes.new("ShaderNodeMapping")
mp.inputs["Location"].default_value = (0.5, 0.5, 0)
mp.inputs["Scale"].default_value = (1.0 / G.PED_W, 1.0 / G.PED_L, 1)
tex = nt.nodes.new("ShaderNodeTexImage")
tex.image = bpy.data.images.load(str(OUT / "face.png"))
tex.extension = "EXTEND"
tex.interpolation = "Cubic"
geo = nt.nodes.new("ShaderNodeNewGeometry")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
rng_ = nt.nodes.new("ShaderNodeMapRange")
rng_.inputs["From Min"].default_value = 0.55
rng_.inputs["From Max"].default_value = 0.90
mixn = nt.nodes.new("ShaderNodeMix")
mixn.data_type = "RGBA"
mixn.inputs["A"].default_value = (*SLATE, 1)
nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
nt.links.new(mp.outputs["Vector"], tex.inputs["Vector"])
nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
nt.links.new(sep.outputs["Z"], rng_.inputs["Value"])
nt.links.new(rng_.outputs["Result"], mixn.inputs["Factor"])
nt.links.new(tex.outputs["Color"], mixn.inputs["B"])
nt.links.new(mixn.outputs["Result"], bsdf.inputs["Base Color"])


def wood_material():
    """A warm wooden table: planks with dark seams, a different grain offset and tone in each, fine pores, a satin varnish."""
    m = bpy.data.materials.new("Wooden table")
    m.use_nodes = True
    n = m.node_tree
    p = n.nodes["Principled BSDF"]
    new = n.nodes.new
    tcd = new("ShaderNodeTexCoord")
    sp = new("ShaderNodeSeparateXYZ")
    n.links.new(tcd.outputs["Object"], sp.inputs["Vector"])
    PW = 2.9                                          # plank width, inches (they run along x)

    def math_(op, a=None, b=None, clamp=False):
        nd = new("ShaderNodeMath")
        nd.operation = op
        nd.use_clamp = clamp
        if a is not None:
            if isinstance(a, (int, float)):
                nd.inputs[0].default_value = a
            else:
                n.links.new(a, nd.inputs[0])
        if b is not None:
            if isinstance(b, (int, float)):
                nd.inputs[1].default_value = b
            else:
                n.links.new(b, nd.inputs[1])
        return nd.outputs[0]
    yp = math_("DIVIDE", sp.outputs["Y"], PW)
    idx = math_("FLOOR", yp)
    loc = math_("SUBTRACT", yp, idx)                  # 0..1 across the plank
    wn = new("ShaderNodeTexWhiteNoise")
    wn.noise_dimensions = "1D"
    n.links.new(idx, wn.inputs["W"])
    rnd = wn.outputs["Value"]
    wn2 = new("ShaderNodeTexWhiteNoise")
    wn2.noise_dimensions = "1D"
    n.links.new(math_("ADD", idx, 37.0), wn2.inputs["W"])
    rnd2 = wn2.outputs["Value"]
    # seam: dark and narrow at both plank edges
    edge = math_("MINIMUM", loc, math_("SUBTRACT", 1.0, loc))
    seamv = new("ShaderNodeMapRange")
    seamv.inputs["From Min"].default_value = 0.004
    seamv.inputs["From Max"].default_value = 0.020
    n.links.new(edge, seamv.inputs["Value"])          # 0 in the seam, 1 on the wood
    # grain coordinates: stretched along x, offset per plank
    wc = new("ShaderNodeCombineXYZ")                  # a slow warp of the rings along the plank (cathedral arcs)
    n.links.new(math_("ADD", math_("MULTIPLY", sp.outputs["X"], 0.07), math_("MULTIPLY", rnd, 40.0)), wc.inputs["X"])
    n.links.new(sp.outputs["Y"], wc.inputs["Y"])
    n.links.new(math_("MULTIPLY", rnd2, 9.0), wc.inputs["Z"])
    warp = new("ShaderNodeTexNoise")
    warp.inputs["Scale"].default_value = 0.8
    warp.inputs["Detail"].default_value = 2.0
    n.links.new(wc.outputs["Vector"], warp.inputs["Vector"])
    comb = new("ShaderNodeCombineXYZ")
    n.links.new(math_("ADD", math_("MULTIPLY", sp.outputs["X"], 0.035), math_("MULTIPLY", rnd, 40.0)), comb.inputs["X"])
    n.links.new(math_("ADD", math_("ADD", sp.outputs["Y"], math_("MULTIPLY", rnd2, 23.0)),
                      math_("MULTIPLY", math_("SUBTRACT", warp.outputs["Fac"], 0.5), 6.5)), comb.inputs["Y"])
    n.links.new(math_("MULTIPLY", rnd, 9.0), comb.inputs["Z"])
    wave = new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.wave_profile = "SIN"
    wave.inputs["Scale"].default_value = 1.7
    wave.inputs["Distortion"].default_value = 3.2
    wave.inputs["Detail"].default_value = 3.0
    wave.inputs["Detail Scale"].default_value = 1.6
    wave.inputs["Detail Roughness"].default_value = 0.55
    n.links.new(comb.outputs["Vector"], wave.inputs["Vector"])
    # soft tonal variation, and fine pores / fibres (very stretched)
    tone = new("ShaderNodeTexNoise")
    tone.inputs["Scale"].default_value = 0.55
    tone.inputs["Detail"].default_value = 4.0
    n.links.new(comb.outputs["Vector"], tone.inputs["Vector"])
    comb2 = new("ShaderNodeCombineXYZ")
    n.links.new(math_("MULTIPLY", sp.outputs["X"], 0.9), comb2.inputs["X"])
    n.links.new(math_("MULTIPLY", math_("ADD", sp.outputs["Y"], math_("MULTIPLY", rnd, 11.0)), 15.0), comb2.inputs["Y"])
    fibre = new("ShaderNodeTexNoise")
    fibre.inputs["Scale"].default_value = 1.0
    fibre.inputs["Detail"].default_value = 3.0
    fibre.inputs["Roughness"].default_value = 0.65
    n.links.new(comb2.outputs["Vector"], fibre.inputs["Vector"])
    mixw = math_("ADD", math_("MULTIPLY", wave.outputs["Fac"], 0.62), math_("MULTIPLY", tone.outputs["Fac"], 0.55))
    ramp = new("ShaderNodeValToRGB")
    cr = ramp.color_ramp
    cr.elements[0].position = 0.18
    cr.elements[0].color = (0.115, 0.050, 0.020, 1)
    cr.elements[1].position = 0.92
    cr.elements[1].color = (0.50, 0.265, 0.115, 1)
    e = cr.elements.new(0.5)
    e.color = (0.27, 0.125, 0.052, 1)
    n.links.new(mixw, ramp.inputs["Fac"])
    # per-plank tint, pores darken a little
    tint = math_("ADD", 0.86, math_("MULTIPLY", rnd2, 0.30))
    pores = math_("ADD", 0.78, math_("MULTIPLY", fibre.outputs["Fac"], 0.40))
    k1 = new("ShaderNodeMix")
    k1.data_type = "RGBA"
    k1.blend_type = "MULTIPLY"
    k1.inputs["Factor"].default_value = 1.0
    n.links.new(ramp.outputs["Color"], k1.inputs["A"])
    cc = new("ShaderNodeCombineXYZ")
    for ax in ("X", "Y", "Z"):
        n.links.new(math_("MULTIPLY", tint, pores), cc.inputs[ax])
    n.links.new(cc.outputs["Vector"], k1.inputs["B"])
    k2 = new("ShaderNodeMix")
    k2.data_type = "RGBA"
    k2.blend_type = "MULTIPLY"
    k2.inputs["Factor"].default_value = 1.0
    n.links.new(k1.outputs["Result"], k2.inputs["A"])
    sc = new("ShaderNodeCombineXYZ")
    sm = math_("ADD", 0.12, math_("MULTIPLY", seamv.outputs["Result"], 0.88))
    for ax in ("X", "Y", "Z"):
        n.links.new(sm, sc.inputs[ax])
    n.links.new(sc.outputs["Vector"], k2.inputs["B"])
    n.links.new(k2.outputs["Result"], p.inputs["Base Color"])
    rough = math_("ADD", 0.34, math_("MULTIPLY", fibre.outputs["Fac"], 0.22))
    n.links.new(rough, p.inputs["Roughness"])
    p.inputs["Coat Weight"].default_value = 0.14
    p.inputs["Coat Roughness"].default_value = 0.35
    bump = new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.07
    bump.inputs["Distance"].default_value = 0.02
    n.links.new(math_("ADD", fibre.outputs["Fac"], math_("MULTIPLY", wave.outputs["Fac"], 0.1)), bump.inputs["Height"])
    n.links.new(bump.outputs["Normal"], p.inputs["Normal"])
    return m


def finish(obj, name, mat, bevel=0.0, segments=4):
    obj.name = name
    obj.data.materials.append(mat)
    if bevel:
        mod = obj.modifiers.new("Rolled edge", "BEVEL")
        mod.width = bevel
        mod.segments = segments
        normal = obj.modifiers.new("Machined normals", "WEIGHTED_NORMAL")
        normal.keep_sharp = True
    return obj


def box(name, loc, dims, mat, bevel=0.035, segments=4):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return finish(o, name, mat, bevel, segments)


def rounded_box(name, loc, dims, mat, corner, bevel, segments=8):
    """A box with rounded vertical corners (the die-cast case) and a small rolled edge."""
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc)
    o = bpy.context.object
    o.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    me = o.data
    attr = me.attributes.new("bevel_weight_edge", "FLOAT", "EDGE")
    for e in me.edges:
        a, b = me.vertices[e.vertices[0]].co, me.vertices[e.vertices[1]].co
        if abs(a.x - b.x) < 1e-6 and abs(a.y - b.y) < 1e-6:        # a vertical edge
            attr.data[e.index].value = 1.0
    o.name = name
    me.materials.append(mat)
    m1 = o.modifiers.new("Corners", "BEVEL")
    m1.width = corner
    m1.segments = 24
    m1.limit_method = "WEIGHT"
    m2 = o.modifiers.new("Rolled edge", "BEVEL")
    m2.width = bevel
    m2.segments = segments
    m2.limit_method = "ANGLE"
    m2.angle_limit = math.radians(30)
    for f in me.polygons:
        f.use_smooth = True
    return o


def cyl(name, loc, r, h, mat, rot=(0, 0, 0), bevel=0.012, n=96):
    bpy.ops.mesh.primitive_cylinder_add(vertices=n, radius=r, depth=h, location=loc, rotation=rot)
    o = bpy.context.object
    for f in o.data.polygons:
        f.use_smooth = len(f.vertices) == 4
    return finish(o, name, mat, bevel)


def lathe(name, x, y, z0, profile, mat, seg=160):
    """A turned part from (z, r) rings."""
    bm = bmesh.new()
    loops = []
    for zf, rf in profile:
        loops.append([bm.verts.new((rf * math.cos(i * math.tau / seg), rf * math.sin(i * math.tau / seg), zf)) for i in range(seg)])
    for la, lb in zip(loops, loops[1:]):
        for i in range(seg):
            j = (i + 1) % seg
            bm.faces.new((la[i], la[j], lb[j], lb[i]))
    cap = bm.verts.new((0, 0, profile[-1][0]))
    for i in range(seg):
        bm.faces.new((loops[-1][i], loops[-1][(i + 1) % seg], cap))
    bm.faces.new(list(reversed(loops[0])))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for f in me.polygons:
        f.use_smooth = True
    o = bpy.data.objects.new(name, me)
    o.location = (x, y, z0)
    scene.collection.objects.link(o)
    me.materials.append(mat)
    return o


def knob_profile(R, h):
    """The pedal's big black knob: a straight skirt, a rounded shoulder, a slightly domed top."""
    pts = [(0.00, 0.96 * R), (0.02 * h, R), (0.62 * h, R), (0.70 * h, 0.985 * R)]
    for k in range(1, 11):
        a = k / 10.0 * math.pi / 2
        pts.append((0.70 * h + 0.30 * h * math.sin(a), 0.985 * R * math.cos(a) + 0.0001))
    return pts


H = G.PED_H
table = box("Wooden table", (0, 0, -0.5), (400, 400, 1.0), wood_material(), 0)
TABLE = [table]
rounded_box("Die-cast box", (0, 0, H / 2), (G.PED_W, G.PED_L, H), enamel, 0.42, 0.07, 10)
box("Base plate", (0, 0, 0.012), (G.PED_W - 0.9, G.PED_L - 0.9, 0.04), rubber, 0.01)

anchors = {"knobs": {}, "keys": {}, "tacts": {}, "leds": {}, "footswitch": {}}
U = G.UNIT


def plane(name, x, y, z, r):
    return dict(c=(x, y, z), ex=(x + r, y, z), ey=(x, y + r, z), ez=(x, y, z - r))


KR = G.KNOB_R * U
KH = 0.36
for name, (u, v) in G.KNOBS.items():
    x, y = G.model_xy(u, v)
    cyl("Pot nut", (x, y, H + 0.012), KR * 0.7, 0.024, nickel, bevel=0.004, n=6)
    lathe("Knob " + name, x, y, H + 0.03, knob_profile(KR, KH), black)
    anchors["knobs"][name] = plane(name, x, y, H + 0.03 + 0.74 * KH, KR)
    anchors["knobs"][name + "_top"] = plane(name, x, y, H + 0.03 + 0.97 * KH, KR)

KEYR = G.KEY_R * U
KEYH = 0.075
for name, (u, v) in G.KEYS.items():
    x, y = G.model_xy(u, v)
    cyl("Touch key", (x, y, H + KEYH / 2), KEYR, KEYH, key_black, bevel=0.024, n=64)
    anchors["keys"][name] = plane(name, x, y, H + KEYH, KEYR * 0.88)

TR = G.TACT_R * U
TH = 0.105
for name, (u, v) in G.TACTS.items():
    x, y = G.model_xy(u, v)
    cyl("Tact button", (x, y, H + TH / 2), TR, TH, key_black, bevel=0.028, n=64)
    anchors["tacts"][name] = plane(name, x, y, H + TH, TR * 0.85)

# footswitches: a periwinkle ring, a washer, the hex nut, a bushing, the plunger
for name, (u, v) in G.STOMPS.items():
    fx, fy = G.model_xy(u, v)
    cyl("Switch ring", (fx, fy, H + 0.010), 0.355, 0.020, lilac_metal, bevel=0.006)
    cyl("Switch washer", (fx, fy, H + 0.024), 0.300, 0.016, nickel, bevel=0.004)
    o = cyl("Switch nut", (fx, fy, H + 0.066), 0.280, 0.070, chrome, bevel=0.012, n=6)
    o.rotation_euler = (0, 0, math.radians(21))
    cyl("Switch bushing", (fx, fy, H + 0.140), 0.215, 0.090, chrome, bevel=0.011)
    cyl("Switch plunger", (fx, fy, H + 0.255), 0.172, 0.170, chrome, bevel=0.036)
    anchors["footswitch"][name] = dict(c=(fx, fy, H + 0.34), top=(fx, fy + 0.30, H + 0.30), bottom=(fx, fy - 0.33, H),
                                       left=(fx - 0.36, fy, H + 0.1), right=(fx + 0.36, fy, H + 0.1))

# the lamps: dark glass lenses in a bezel (the lit state is drawn by the skin)
for name, (u, v, r) in G.LEDS.items():
    lx, ly = G.model_xy(u, v)
    cyl("Lamp bezel", (lx, ly, H + 0.012), (r + 1.3) * U, 0.024, chrome, bevel=0.007, n=48)
    cyl("Lamp lens", (lx, ly, H + 0.026), r * U, 0.030, lens, bevel=0.012, n=48)
    anchors["leds"][name] = dict(c=(lx, ly, H + 0.04), ex=(lx + r * U, ly, H + 0.04), ey=(lx, ly + r * U, H + 0.04))

# jacks on the back wall (out of sight from the camera, but there)
for u in G.JACKS_U:
    jx, _ = G.model_xy(u, 0)
    jy = G.PED_L / 2
    rot = (math.pi / 2, 0, 0)
    cyl("Jack nut", (jx, jy + 0.03, 0.82), 0.20, 0.05, nickel, rot, bevel=0.01, n=6)

PEDAL = [o for o in bpy.data.objects if o not in TABLE]


def area(name, loc, power, color, size, height, aim=(0, 0, 1.0)):
    bpy.ops.object.light_add(type="AREA", location=loc)
    ob = bpy.context.object
    ob.name = name
    ob.rotation_euler = (Vector(aim) - ob.location).to_track_quat("-Z", "Y").to_euler()
    ob.data.energy = power
    ob.data.color = color
    ob.data.shape = "RECTANGLE"
    ob.data.size = size
    ob.data.size_y = height


area("Key softbox", (-7.5, 3.5, 11), 1900, (1.0, 0.93, 0.82), 8, 6)
area("Front fill", (1.5, -10, 6), 380, (1.0, 0.95, 0.90), 9, 3)
area("Right edge", (9, 1, 5), 420, (0.80, 0.88, 1.0), 4, 6)
area("Back strip", (0, 10, 6), 520, (1.0, 0.84, 0.66), 10, 1.4)
bpy.ops.object.light_add(type="SPOT", location=(-1.0, -1.5, 15))     # a pool of light: the table falls away at the edges
pool = bpy.context.object
pool.name = "Pool"
pool.rotation_euler = (Vector((0.5, 0.2, 0)) - pool.location).to_track_quat("-Z", "Y").to_euler()
pool.data.energy = 900
pool.data.spot_size = math.radians(58)
pool.data.spot_blend = 1.0
pool.data.color = (1.0, 0.90, 0.76)
pool.data.shadow_soft_size = 3.0

# camera: in front of and above the pedal, to its right so the right wall shows, the pedal framed on the left of the screen
TILT = math.radians(17)
DIST = 25.6
CAMX = 2.2
PXIN = 1280 * 70.0 / 36.0 / DIST
target = Vector((CAMX, -0.1, H * 0.5))
bpy.ops.object.camera_add(location=target + Vector((0, -math.sin(TILT) * DIST, math.cos(TILT) * DIST)))
cam = bpy.context.object
cam.rotation_euler = (Vector((0, math.sin(TILT), -math.cos(TILT)))).to_track_quat("-Z", "Y").to_euler()
cam.data.type = "PERSP"
cam.data.lens = 70
PED_SCREEN_X = 318.0
cam.data.shift_x = ((640.0 - CAMX * PXIN) - PED_SCREEN_X) / 1280.0
cam.data.shift_y = -0.02
scene.camera = cam
bpy.context.view_layer.update()


def pixel(pos):
    v = world_to_camera_view(scene, cam, Vector(pos))
    return [round(SW * v.x, 2), round(SH * (1 - v.y), 2)]


def P_(d):
    return {k: pixel(v) for k, v in d.items()}


layout = {"knobs": {k: P_(d) for k, d in anchors["knobs"].items()},
          "keys": {k: P_(d) for k, d in anchors["keys"].items()},
          "tacts": {k: P_(d) for k, d in anchors["tacts"].items()},
          "leds": {k: P_(d) for k, d in anchors["leds"].items()},
          "footswitch": {k: P_(d) for k, d in anchors["footswitch"].items()}}
oi = G.OLED_IN
layout["oled"] = [pixel((*G.model_xy(u, v), H)) for u, v in ((oi[0], oi[1]), (oi[2], oi[1]), (oi[0], oi[3]), (oi[2], oi[3]))]  # tl tr bl br
corners = [pixel((sx * G.PED_W / 2, sy * G.PED_L / 2, z)) for sx in (-1, 1) for sy in (-1, 1) for z in (0, H)]
layout["box"] = [min(c[0] for c in corners), min(c[1] for c in corners), max(c[0] for c in corners), max(c[1] for c in corners)]
(OUT / "anchors.json").write_text(json.dumps(layout, indent=1) + "\n")
scene.render.filepath = str(OUT / ("pedal_draft.png" if DRAFT else "pedal.png"))
bpy.ops.render.render(write_still=True)

# the empty table, for the other pages
for o in PEDAL:
    o.hide_render = True
scene.render.filepath = str(OUT / ("table_draft.png" if DRAFT else "table.png"))
bpy.ops.render.render(write_still=True)
